"""Two durable stages. One worker per space, no provider or vector calls on capture."""
import json
import os
import struct
import secrets
import time
from pathlib import Path

from pydantic import Field, ValidationError

from . import identities, memory_store as ms, spaces
from .memory_models import Models, Screening
from .linked import WRAPPED, controls
from .private_reader import private_reader
from .storage import Store


class Observation(identities.Conversation):
    event: str = Field(pattern='^[0-9a-f]{64}$')
    binding: str = Field(pattern='^[0-9a-f]{64}$')
    text: str = Field(min_length=1, max_length=800)


class Capture:
    def __init__(self, root, instance, token, allowed, scope):
        if (not token.isascii() or len(token) != 64 or not allowed or not instance
                or scope not in ('synthetic','personal')):
            raise ValueError('Configure capture separately')
        self.root, self.instance, self.token, self.allowed, self.scope = root, instance, token, set(allowed), scope

    def valid(self, header):
        return header.isascii() and secrets.compare_digest(header, 'Bearer ' + self.token)

    def project(self, query):
        try:
            item = Observation.model_validate(query)
        except ValidationError:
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
                accepted = ms.enqueue(space, event=item.event, subject=match.subject, text=item.text,
                                      origin='user', authorized=True, scope=self.scope,
                                      capture_generation=generation)
            except ValueError:
                return None
        return dict(accepted=accepted)


def factory():
    env = os.environ
    key = env['OBSERVATORY_CAPTURE_TOKEN']
    if key == env.get('OBSERVATORY_LINK_TOKEN'):
        raise ValueError('Use a distinct write credential')
    root = Store(Path(env['OBSERVATORY_CONFIG']), Path(env['OBSERVATORY_DATA']))
    spaces.require_current(root)
    grant = Capture(root, env['OBSERVATORY_INSTANCE'], key, env['OBSERVATORY_CAPTURE_SPACES'].split(','),
                    env['OBSERVATORY_CAPTURE_SCOPE'])
    return private_reader(grant, '/local/v1/observe', 16384)


def detail(decision):
    return json.dumps(decision.detail) if isinstance(decision, Screening) else None


def check(decision):
    if decision not in ('keep','review','skip'):
        raise ValueError('Invalid decision')
    return 'kept' if decision == 'keep' else decision


class Interrupted(Exception):
    """The previously selected work no longer has valid inputs."""


class Worker:
    def __init__(self, store, models, embedder, *, similarity=.56, dream_interval=None):
        if not 0 < similarity <= 1 or (dream_interval is not None and not 1 <= dream_interval <= 31536000):
            raise ValueError('Invalid synthesis or dreaming setting')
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
        assessment = self.models.assess(text, reading)
        state = check(assessment)
        # A correction already invalidated its predecessor. Never discard the
        # replacement as incidental and leave the owner with neither source.
        if row['replaces'] is not None and state == 'skip':
            state = 'review'
        if state == 'kept':
            self._require_event(row['event'])
        vector = self.vector(reading) if state == 'kept' else None
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if ms.paused(db):
                return
            if not db.execute('''UPDATE experiences SET state=?, reason=NULL, screening=?,
                     source=CASE WHEN ?='skip' THEN NULL ELSE source END
                     WHERE event=? AND state='pending' ''', (state, detail(assessment), state, row['event'])).rowcount:
                return
            if state != 'skip':
                key = ms.add(db, subject, view, 'interpretation', reading, vector, event=row['event'],
                             state='current' if vector else 'review')
                if vector:
                    db.execute("INSERT INTO synthesis_jobs(memory,state) VALUES(?,'pending')", (key,))

    def _connect(self, key):
        # A queued source can be withdrawn before this job starts.
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if ms.paused(db):
                return
            focus = db.execute("SELECT * FROM memories WHERE id=? AND state='current'", (key,)).fetchone()
            if not focus:
                db.execute("UPDATE synthesis_jobs SET state='skip',reason=NULL WHERE memory=? AND state='pending'", (key,))
                return
            subject, view = focus['subject'], focus['perspective']
            rows = ms.active(db, subject, view, ('interpretation',))
            v = db.execute('SELECT * FROM memory_vectors WHERE memory=?', (key,)).fetchone()
            if not v or (v['model'], v['revision']) != (self.embedder.profile.model, ms.revision(self.embedder)):
                raise ValueError('Missing or incompatible memory vector; reindex')
            vector = ms.Vector(v['model'], v['revision'], struct.unpack(f"{v['dimensions']}f", v['embedding']))
            others = [k for k, score in vector.rank(db, rows) if k != key and score >= self.similarity]
            ids = [key, *others]
            # Overlapping repairs can converge on the same cohort. Neither
            # duplicate an existing result nor ask a model to overrule a hold.
            prior = db.execute('''SELECT m.state,m.id FROM memories m JOIN supports s ON m.id=s.derived
                WHERE m.kind='understanding' AND m.state IN ('current','review')
                AND m.subject=? AND m.perspective=? GROUP BY m.id
                HAVING count(*)=? AND count(*)=sum(s.source IN (SELECT value FROM json_each(?)))''',
                (subject, view, len(ids), json.dumps(ids))).fetchone()
            if prior:
                # A held cohort already has its own review receipt (possibly
                # closed by the owner). This duplicate job has nothing to do.
                db.execute("""UPDATE synthesis_jobs SET state=?,reason=NULL,proposal=?
                              WHERE memory=? AND state='pending'""",
                           ('skip' if prior[0] == 'review' else 'kept', prior[1], key))
                return
        def checkpoint():
            with self.store.connection() as db:
                db.execute('BEGIN')
                if ms.paused(db) or ms.active(db, subject, view, ('interpretation',)) != rows:
                    raise Interrupted

        values = [rows[i]['body'] for i in ids]
        # Keep contrary examples. Identical retellings alone cannot prove a pattern.
        state, result, vec, assessment = 'skip', None, None, None
        if len(set(' '.join(s.casefold().split()) for s in values)) > 1:
            extra = {'checkpoint':checkpoint} if isinstance(self.models, Models) else {}
            checkpoint()
            result = getattr(self.models, 'combine', self.models.understand)(values, view, **extra)
            if result is not None:
                ms.check_text(result)
                checkpoint()
                assessment = getattr(self.models, 'verify_all', self.models.screen)(values, result, **extra)
                state = check(assessment)
                if state == 'kept':
                    checkpoint()
                    vec = self.vector(result)
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if ms.paused(db) or ms.active(db, subject, view, ('interpretation',)) != rows:
                return  # retry from a fresh snapshot
            if db.execute('SELECT * FROM memory_vectors WHERE memory=?', (key,)).fetchone() != v:
                return  # an operator rebuilt the index during inference
            if not db.execute("UPDATE synthesis_jobs SET state=?, reason=NULL, screening=?,proposal=NULL WHERE memory=? AND state='pending'",
                              (state,detail(assessment),key)).rowcount:
                return
            # Previous narrower hypotheses must not survive counterexamples or abstention.
            old = [r[0] for r in db.execute('''SELECT m.id FROM memories m JOIN supports s ON m.id=s.derived
                WHERE m.kind='understanding' AND m.state='current' GROUP BY m.id
                HAVING count(*)=sum(s.source IN (SELECT value FROM json_each(?)))''', (json.dumps(ids),))]
            ms.retire(db, old)
            if state != 'skip':
                proposal = ms.add(db, subject, view, 'understanding', result, vec, sources=ids,
                                  state='current' if vec else 'review')
                db.execute('UPDATE synthesis_jobs SET proposal=? WHERE memory=?', (proposal,key))

    def step(self):
        with self.store.connection() as db:
            db.execute('BEGIN')
            if ms.paused(db):
                return False
            job = db.execute("SELECT memory FROM synthesis_jobs WHERE state='pending' ORDER BY memory LIMIT 1").fetchone()
            if not job:
                row = db.execute("SELECT * FROM experiences WHERE state='pending' ORDER BY rowid LIMIT 1").fetchone()
                if not row:
                    return False
        table, column, key = ('synthesis_jobs','memory',job[0]) if job else ('experiences','event',row['event'])
        try:
            self._connect(key) if job else self._read(row)
        except Interrupted:
            return True
        except Exception as exc:
            # No raw outputs, text, addresses or provider diagnostics in the queue.
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if ms.paused(db):
                    return False
                db.execute(f'''UPDATE {table} SET attempts=attempts+1,reason=?,
                    state=CASE WHEN attempts>=2 THEN 'review' ELSE 'pending' END
                    WHERE {column}=? AND state='pending' ''', (type(exc).__name__,key))
        return True

    def run(self, stop, *, poll=1):
        import fcntl
        import logging
        from .dreaming import due
        with (self.store.data/'learning.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
