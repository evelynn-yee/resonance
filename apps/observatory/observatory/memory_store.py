"""Private, agent-local lineage. No model calls inside write transactions."""
import hashlib
import json
import math
import re
from dataclasses import dataclass

import sqlite_vec

from .interpretation_index import revision
from .processor import now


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


def _withdraw(db, event):
    if not db.execute("UPDATE experiences SET state='withdrawn',source=NULL WHERE event=? AND state!='withdrawn'",
                      (event,)).rowcount:
        raise ValueError('Not a current event')
    retire(db, [r[0] for r in db.execute('SELECT id FROM memories WHERE event=?', (event,))])


def withdraw(store, event):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        steward(db)
        _withdraw(db, event)


def enqueue(store, *, event, subject, text, perspective='person', scope, authorized, origin, replaces=None,
            veto=False, capacity=128):
    """Trusted owner ingress. A correction must explicitly identify the old event."""
    if (authorized is not True or veto is not False or scope not in ('personal','synthetic')
            or perspective not in ('person','self','relationship')
            or origin != ('user' if perspective == 'person' else 'self')
            or not re.fullmatch(r'[\w.:-]{1,128}', event) or not text.strip() or len(text) > 800
            or 'Observatory ·' in text or '\x00' in text):
        return False
    digest = hashlib.sha256(json.dumps([subject, perspective, scope, text, replaces]).encode()).hexdigest()
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if (steward(db) == subject) != (perspective == 'self') or not db.execute(
                'SELECT 1 FROM identities WHERE subject=?', (subject,)).fetchone():
            raise ValueError('Wrong perspective')
        # Never seed a personal notebook with demonstration memories or vice versa.
        if db.execute('SELECT 1 FROM experiences WHERE scope!=? LIMIT 1', (scope,)).fetchone():
            raise ValueError('Use separate spaces for synthetic and personal learning')
        old = db.execute('SELECT state,fingerprint FROM experiences WHERE event=?', (event,)).fetchone()
        if old:
            return old['state'] != 'withdrawn' and old['fingerprint'] == digest
        if db.execute("SELECT count(*) FROM experiences WHERE state='pending'").fetchone()[0] >= capacity:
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

    @classmethod
    def make(cls, model, values):
        norm = math.hypot(*values)
        if not 2 <= len(values) <= 4096 or not math.isfinite(norm) or not norm:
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
          AND dimensions=? AND memory IN (SELECT value FROM json_each(?)) ORDER BY score DESC, memory DESC''',
                          (sqlite_vec.serialize_float32(self.values), self.model, self.revision,
                           len(self.values), json.dumps(list(keys)))).fetchall()
        if len(rows) != len(keys) or any(row[1] is None for row in rows):
            raise ValueError('Incomplete vector index; rebuild before synthesis')
        return [(r[0], r[1]) for r in rows]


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
    with store.connection() as db:
        steward(db)
        sql = "SELECT id,kind,body FROM memories WHERE state='current' ORDER BY id"
        rows = db.execute(sql).fetchall()
    vectors = []
    for i in range(0, len(rows), 8):
        batch = rows[i:i+8]
        values = model.embed([searchable(r['kind'], r['body']) for r in batch])
        vectors.extend((row[0], Vector.make(model, v)) for row, v in zip(batch, values, strict=True))
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if rows != db.execute(sql).fetchall():
            raise ValueError('Changed while indexing')
        for key, vector in vectors:
            vector.save(db, key)
    return len(vectors)
