"""Private, agent-local lineage. No model calls inside write transactions."""
import hashlib
import json
import math
import os
import re
import struct
from dataclasses import dataclass

import sqlite_vec

from .processor import now
from .memory_text import valid_source


def revision(model):
    return os.getenv('OBSERVATORY_EMBED_REVISION') or model.profile.model


def steward(db):
    row = db.execute('SELECT agent FROM steward').fetchone()
    if not row:
        raise ValueError('An agent space is required')
    return row[0]


def check_text(text):
    if (not isinstance(text, str) or not text.strip() or len(text.encode()) > 800
            or not text.isprintable() or 'Observatory ·' in text):
        raise ValueError('Invalid derived text')
    return text


def retire(db, ids):
    # A withdrawn source invalidates every dependent, even a cached card.
    db.execute('''WITH RECURSIVE affected(id) AS (
        SELECT value FROM json_each(?) UNION SELECT derived FROM supports JOIN affected ON source=id)
        UPDATE memories SET state='retired' WHERE id IN affected AND state!='retired' ''', (json.dumps(list(ids)),))


def paused(db):
    return bool(db.execute('SELECT paused FROM runtime WHERE id=1').fetchone()[0])


def _withdraw(db, event):
    if not db.execute("UPDATE experiences SET state='withdrawn',source=NULL WHERE event=? AND state!='withdrawn'",
                      (event,)).rowcount:
        raise ValueError('Not a current event')
    row = db.execute('SELECT id FROM memories WHERE event=?', (event,)).fetchone()
    if not row:
        return
    key = row[0]
    patterns = [r[0] for r in db.execute('''SELECT id FROM memories JOIN supports ON derived=id
        WHERE source=? AND kind='understanding' AND state='current' ''', (key,))]
    db.execute("UPDATE synthesis_jobs SET state='skip',reason=NULL WHERE memory=? AND state='pending'", (key,))
    retire(db, [key])
    # Similarity is not transitive. Search from all eligible survivors, reusing
    # identical current or held cohorts. Never reopen a held or failed job.
    if patterns:
        db.execute("""WITH survivors AS (
            SELECT derived,source FROM supports JOIN memories i ON i.id=source
            WHERE derived IN (SELECT value FROM json_each(?)) AND i.state='current')
            UPDATE synthesis_jobs SET state='pending',attempts=0,reason=NULL,proposal=NULL,screening=NULL
            WHERE closed=0 AND state IN ('kept','skip') AND memory IN (
                SELECT source FROM survivors WHERE derived IN (
                    SELECT derived FROM survivors GROUP BY derived HAVING count(*)>=2))""", (json.dumps(patterns),))


def withdraw(store, event):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        steward(db)
        _withdraw(db, event)


def retry(store, event):
    """Only exhausted operational failures; never reconsider a substantive hold."""
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        steward(db)
        if paused(db):
            return 0
        n = db.execute('''UPDATE experiences SET state='pending',attempts=0,reason=NULL
            WHERE event=? AND state='review' AND reason IS NOT NULL AND attempts>=3
            AND (SELECT count(*) FROM experiences WHERE state='pending') < 128
            AND NOT EXISTS (SELECT 1 FROM memories WHERE event=experiences.event)''', (event,)).rowcount
        n += db.execute('''UPDATE synthesis_jobs SET state='pending',attempts=0,reason=NULL,proposal=NULL,screening=NULL
            WHERE closed=0 AND memory IN (SELECT id FROM memories WHERE event=? AND state='current')
            AND state='review' AND reason IS NOT NULL AND attempts>=3''', (event,)).rowcount
        return n


def enqueue(store, *, event, subject, text, perspective='person', scope, authorized, origin, replaces=None,
            veto=False, capacity=128, capture_generation=None):
    """Trusted owner ingress. A correction must explicitly identify the old event."""
    if (authorized is not True or veto is not False or scope not in ('personal','synthetic')
            or perspective not in ('person','self','relationship')
            or origin != ('user' if perspective == 'person' else 'self')
            or not isinstance(event, str) or not re.fullmatch(r'[\w.:-]{1,128}', event)
            or not valid_source(text)
            or (replaces is not None and (not isinstance(replaces, str) or not replaces))):
        return False
    digest = hashlib.sha256(json.dumps([subject, perspective, scope, text, replaces]).encode()).hexdigest()
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if capture_generation is not None and (type(capture_generation) is not int or not db.execute(
                'SELECT 1 FROM notebook WHERE singleton=1 AND recall=1 AND capture=1 AND generation=?',
                (capture_generation,)).fetchone()):
            return False
        if (steward(db) == subject) != (perspective == 'self') or not db.execute(
                'SELECT 1 FROM identities WHERE subject=?', (subject,)).fetchone():
            raise ValueError('Wrong perspective')
        # Never seed a personal notebook with demonstration memories or vice versa.
        if db.execute('SELECT 1 FROM experiences WHERE scope!=? LIMIT 1', (scope,)).fetchone():
            raise ValueError('Use separate spaces for synthetic and personal learning')
        old = db.execute('SELECT state,fingerprint FROM experiences WHERE event=?', (event,)).fetchone()
        if old:
            return old['state'] != 'withdrawn' and old['fingerprint'] == digest
        if paused(db) or db.execute("SELECT count(*) FROM experiences WHERE state='pending' AND event IS NOT ?",
                                    (replaces,)).fetchone()[0] >= capacity:
            return False
        if replaces:
            prior = db.execute('SELECT subject,perspective,scope FROM experiences WHERE event=?', (replaces,)).fetchone()
            if not prior or tuple(prior) != (subject, perspective, scope):
                raise ValueError('Mismatched correction')
            _withdraw(db, replaces)
        db.execute('''INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,replaces,state)
                      VALUES(?,?,?,?,?,?,?,?,'pending')''',
                   (event, subject, perspective, scope, now(), text, digest, replaces))
    return True


@dataclass(frozen=True)
class Vector:
    model: str
    revision: str
    values: tuple

    def __post_init__(self):
        if (not all(isinstance(s, str) and s.strip() for s in (self.model, self.revision))
                or not 2 <= len(self.values) <= 4096
                or not math.isclose(math.hypot(*self.values), 1., abs_tol=1e-5)):
            raise ValueError('Invalid normalized embedding')

    @classmethod
    def make(cls, model, values):
        if not 2 <= len(values) <= 4096 or any(type(x) not in (int, float) for x in values):
            raise ValueError('Invalid embedding')
        norm = math.hypot(*values)
        if not math.isfinite(norm) or not norm:
            raise ValueError('Invalid embedding')
        return cls(model.profile.model, revision(model), tuple(x/norm for x in values))

    def save(self, db, key):
        db.execute('INSERT OR REPLACE INTO memory_vectors VALUES(?,?,?,?,?)',
                   (key, self.model, self.revision, len(self.values), sqlite_vec.serialize_float32(self.values)))

    def rank(self, db, keys):
        if not keys:
            return []
        db.enable_load_extension(True)
        try:
            sqlite_vec.load(db)
        finally:
            db.enable_load_extension(False)
        rows = db.execute('''SELECT memory,1-vec_distance_cosine(embedding,?) score
          FROM memory_vectors JOIN memories ON id=memory WHERE state='current' AND model=? AND revision=?
          AND dimensions=? AND memory IN (SELECT value FROM json_each(?)) AND typeof(embedding)='blob'
          AND abs(vec_distance_L2(embedding,zeroblob(4*dimensions))-1)<=0.00001
          ORDER BY score DESC, memory DESC''',
                          (sqlite_vec.serialize_float32(self.values), self.model, self.revision,
                           len(self.values), json.dumps(list(keys)))).fetchall()
        if len(rows) != len(keys) or any(row[1] is None or not math.isfinite(row[1]) for row in rows):
            raise ValueError('Incomplete vector index; rebuild before synthesis')
        return [(r[0], r[1]) for r in rows]


def verify_vectors(db):
    """Offline verification needs neither an embedding service nor the SQLite extension."""
    if db.execute('''SELECT 1 FROM memories LEFT JOIN memory_vectors ON memory=id
                     WHERE state='current' AND memory IS NULL LIMIT 1''').fetchone():
        raise ValueError('Missing memory vector; reindex')
    expected = None
    for name, rev, dims, blob, state in db.execute('''SELECT model,revision,dimensions,embedding,state
            FROM memory_vectors LEFT JOIN memories ON memory=id'''):
        if (state != 'current' or type(dims) is not int or not 2 <= dims <= 4096
                or not isinstance(blob, bytes) or len(blob) != dims * 4
                or (expected is not None and expected != (name, rev, dims))):
            raise ValueError('Inconsistent memory index; reindex')
        Vector(name, rev, struct.unpack(f'{dims}f', blob))
        expected = name, rev, dims


def add(db, subject, perspective, kind, body, vector, *, event=None, sources=(), state='current'):
    if (steward(db) == subject) != (perspective == 'self'):
        raise ValueError('Wrong subject')
    if kind != 'card':
        check_text(body)
    if kind == 'interpretation':
        if sources or not db.execute('''SELECT 1 FROM experiences WHERE event=? AND subject=?
                AND perspective=? AND state IN ('pending','kept','review')''', (event, subject, perspective)).fetchone():
            raise ValueError('Missing original')
    else:
        valid = db.execute('''SELECT count(*) FROM memories WHERE id IN (SELECT value FROM json_each(?))
            AND subject=? AND perspective=? AND state='current' AND kind!='card'
            AND (kind='interpretation' OR ?='card')''', (json.dumps(list(sources)), subject, perspective, kind)).fetchone()[0]
        if valid != len(sources) or valid < (2 if kind == 'understanding' else 1):
            raise ValueError('Invalid support')
    if state == 'current' and db.execute('''SELECT 1 FROM memories LEFT JOIN memory_vectors ON memory=id
            WHERE state='current' AND (memory IS NULL OR model!=? OR revision!=? OR dimensions!=?) LIMIT 1''',
            (vector.model, vector.revision, len(vector.values))).fetchone():
        raise ValueError('Incompatible memory index; reindex')
    key = db.execute('''INSERT INTO memories(subject,perspective,kind,body,created,state,event)
        VALUES(?,?,?,?,?,?,?)''', (subject, perspective, kind, body, now(), state, event)).lastrowid
    db.executemany('INSERT INTO supports VALUES(?,?)', [(key, source) for source in sources])
    if state == 'current':
        vector.save(db, key)
    return key


def active(db, subject, perspective, kinds=('interpretation','understanding')):
    return {r['id']: dict(r) for r in db.execute('''SELECT id,kind,body,event FROM memories
            WHERE subject=? AND perspective=? AND state='current' AND kind IN (SELECT value FROM json_each(?))
            ORDER BY id''', (subject, perspective, json.dumps(kinds)))}


def searchable(kind, body):
    if kind != 'card':
        return body
    card = json.loads(body)
    return '\n'.join(f'{k}: {v}' for k, v in sorted(card['fields'].items()) if v) or 'No known properties'


def reindex(store, model):
    # Keep one connection (not a transaction) across inference. data_version
    # also catches competing repairs that leave the same memory IDs in place.
    with store.connection() as db:
        steward(db)
        version = db.execute('PRAGMA data_version').fetchone()[0]
        identity = model.profile.model, revision(model)
        rows = db.execute("SELECT id,kind,body FROM memories WHERE state='current' ORDER BY id").fetchall()
        vectors = []
        for i in range(0, len(rows), 8):
            if version != db.execute('PRAGMA data_version').fetchone()[0]:
                raise ValueError('Changed while indexing')
            batch = rows[i:i+8]
            values = model.embed([searchable(r['kind'], r['body']) for r in batch])
            vectors.extend((row[0], Vector.make(model, v)) for row, v in zip(batch, values, strict=True))
            if identity != (model.profile.model, revision(model)):
                raise ValueError('Embedding model changed while indexing')
        db.execute('BEGIN IMMEDIATE')
        if version != db.execute('PRAGMA data_version').fetchone()[0]:
            raise ValueError('Changed while indexing')
        db.execute('DELETE FROM memory_vectors')
        for key, vector in vectors:
            vector.save(db, key)
        verify_vectors(db)
    return len(vectors)
