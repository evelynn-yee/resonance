"""One receipt, one interpretation. One worker per space, no provider or vector calls on capture."""
import os
import secrets
import time
from contextlib import contextmanager
from pathlib import Path

from pydantic import Field, ValidationError

from . import diagnostics, episodes, identities, memory_store as ms, spaces
from .linked import WRAPPED, controls
from .private_reader import private_reader
from .storage import Store


class Observation(identities.Conversation):
    event: str = Field(pattern='^[0-9a-f]{64}$')
    binding: str = Field(pattern='^[0-9a-f]{64}$')
    text: str = Field(min_length=1, max_length=800)


class Exchange(Observation):
    thread: str = Field(pattern='^[0-9a-f]{64}$')
    reply: str = Field(min_length=1, max_length=2000)


class Capture:
    def __init__(self, root, instance, token, allowed, scope, *, episode_mode=False):
        if type(episode_mode) is not bool:
            raise ValueError("Choose episode capture explicitly")
        self.episode_mode = episode_mode
        if (not token.isascii() or len(token) != 64 or not allowed or not instance
                or scope not in ('synthetic','personal')):
            raise ValueError('Configure capture separately')
        self.root, self.instance, self.token, self.allowed, self.scope = root, instance, token, set(allowed), scope

    def valid(self, header):
        return header.isascii() and secrets.compare_digest(header, 'Bearer ' + self.token)

    def project(self, query):
        try:
            item = (Exchange if self.episode_mode else Observation).model_validate(query)
        except ValidationError:
            return None
        if self.episode_mode and WRAPPED.search(item.reply):
            return None
        a, b = item.observer, item.sender
        if (a.harness != 'openclaw' or a.instance != self.instance or b.instance != self.instance
                or b.kind != 'human' or b.harness not in ('openclaw','discord') or WRAPPED.search(item.text)):
            return None
        # Serialize with unlink/relink in the owner registry until the local commit.
        with self.root.connection() as registry:
            registry.execute('BEGIN IMMEDIATE')
            match = identities.resolve(self.root, item)
            if not match or match.space not in self.allowed:
                return None
            space = spaces.lookup(self.root, match.space)
            policy = controls(space)
            if not policy:
                return None
            _, capture, generation = policy
            if not capture or not secrets.compare_digest(item.binding, match.capture_binding(generation)):
                return None
            try:
                if self.episode_mode:
                    accepted = episodes.capture(space, item, match.subject, self.scope, generation)
                else:
                    accepted = ms.enqueue(space, event=item.event, subject=match.subject, text=item.text,
                                          origin='user', authorized=True, scope=self.scope,
                                          capture_generation=generation)
            except ValueError:
                return None
        if diagnostics.pilot is not None:
            diagnostics.pilot.record_write(match.space, accepted)
        return dict(accepted=accepted)


def factory():
    env = os.environ
    key = env['OBSERVATORY_CAPTURE_TOKEN']
    if key == env.get('OBSERVATORY_LINK_TOKEN'):
        raise ValueError('Use a distinct write credential')
    root = Store(Path(env['OBSERVATORY_CONFIG']), Path(env['OBSERVATORY_DATA']))
    spaces.require_current(root)
    mode = env.get('OBSERVATORY_CAPTURE_MODE','human')
    if mode not in ('human','episodes'):
        raise ValueError('Unknown capture mode')
    grant = Capture(root, env['OBSERVATORY_INSTANCE'], key, env['OBSERVATORY_CAPTURE_SPACES'].split(','),
                    env['OBSERVATORY_CAPTURE_SCOPE'], episode_mode=mode=='episodes')
    return private_reader(grant, '/local/v1/observe', 16384)


class Interrupted(Exception):
    """The previously selected work no longer has valid inputs."""


@contextmanager
def worker_lock(store):
    """Serialize model work per notebook, including one-shot repairs and dreams."""
    import fcntl
    with (store.data/'learning.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Worker:
    def __init__(self, store, models, embedder, *, similarity=.56, dream_interval=None, semantic_themes=False):
        if not 0 < similarity <= 1 or (dream_interval is not None and not 1 <= dream_interval <= 31536000):
            raise ValueError('Invalid similarity or dreaming setting')
        if type(semantic_themes) is not bool:
            raise ValueError('Expected a semantic comparison switch')
        self.semantic_themes = semantic_themes
        self.store, self.models, self.embedder = store, models, embedder
        self.similarity, self.interval = similarity, dream_interval
        with store.connection() as db:
            ms.steward(db)

    def vector(self, text):
        values, = self.embedder.embed([text])
        return ms.Vector.make(self.embedder, values)

    def _require_event(self, event):
        with self.store.connection() as db:
            if ms.paused(db) or not db.execute(
                    "SELECT 1 FROM experiences WHERE event=? AND state='pending'", (event,)).fetchone():
                raise Interrupted

    def _read(self, row):
        subject, view, text = row['subject'], row['perspective'], row['source']
        self._require_event(row['event'])
        reading = ms.check_text(self.models.interpret(text, view))
        self._require_event(row['event'])
        # Fit and safety are not a prediction of long-term importance. A
        # small observation can become decisive months after ingestion.
        decision = self.models.assess(text, reading)
        if decision not in ('keep', 'review'):
            raise ValueError('Unknown fit decision')
        self._require_event(row['event'])
        vector = self.vector(reading) if decision == 'keep' else None
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if ms.paused(db) or not db.execute("""UPDATE experiences SET state=?,reason=NULL
                    WHERE event=? AND state='pending'""",
                    ('kept' if vector else 'review', row['event'])).rowcount:
                return
            ms.add(db, subject, view, 'interpretation', reading, vector, event=row['event'],
                   state='current' if vector else 'review')

    def step(self, *, flush=False):
        with self.store.connection() as db:
            db.execute('BEGIN')
            if ms.paused(db):
                self.models.clear()
                return False
            self.models.prune(db)
            waiting = set()
            for row in db.execute("""SELECT e.*,x.thread FROM experiences e LEFT JOIN exchanges x USING(event)
                                  WHERE e.state='pending' ORDER BY e.rowid"""):
                if row['thread'] in waiting:
                    continue
                turns = episodes.window(db,row,flush)
                if turns != []:
                    break
                waiting.add(row['thread'])
            else:
                return False
        try:
            if turns is None:
                self._read(row)
            else:
                episodes.process(self,row,turns)
        except Interrupted:
            return True
        except Exception as exc:
            # No raw outputs, text, addresses or provider diagnostics in the queue.
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if ms.paused(db):
                    return False
                db.execute('''UPDATE experiences SET attempts=attempts+1,reason=?,
                    state=CASE WHEN attempts>=2 THEN 'review' ELSE 'pending' END
                    WHERE event=? AND state='pending' ''', (type(exc).__name__,row['event']))
        return True

    def run(self, stop, *, poll=1):
        import logging
        from .dreaming import due
        with worker_lock(self.store):
            next_check = 0
            while not stop.is_set():
                busy = self.step()
                if not busy and time.monotonic() >= next_check:
                    try:
                        due(self, time.time())
                    except Exception as exc:
                        logging.warning('Dream not committed (%s)', type(exc).__name__)
                    next_check = time.monotonic() + min(10, self.interval or 10)
                if not busy:
                    stop.wait(poll)
