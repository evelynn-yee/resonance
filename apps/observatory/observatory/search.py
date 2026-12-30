"""Disposable indexes for directional recall, never evidence or card inputs."""
import heapq
import json
import math
import sqlite3
import time

import sqlite_vec


# Plain SQLite must be able to migrate, withdraw and reindex without loading
# sqlite-vec or registering connection-local functions. Sample sign bits from
# the same little-endian float32 blobs used by Vector.rank. Treat zero as
# non-positive so sparse positive vectors don't all share one signature.
BANDS = 8
BITS = 8
EXACT = 384
TERMS = 16
POSTINGS = 24


def _signature(band):
    bits = []
    for bit in range(BITS):
        # Interleave bands, spreading samples across the embedding. For short
        # vectors cycle through coordinates instead of sampling only the first.
        i = (band + bit) % BANDS + BANDS * bit
        pos = f'(({i} * max(dimensions,{BANDS * BITS}) / {BANDS * BITS}) % dimensions + 1) * 4'
        bits.append(f"((substr(embedding,{pos},1) BETWEEN x'01' AND x'7F') << {bit})")
    return ' | '.join(bits)


_COLUMNS = ','.join(f'b{i}' for i in range(BANDS))
_SIGNATURES = ','.join(_signature(i) for i in range(BANDS))
_REFRESH = f'''UPDATE recall_entries SET ({_COLUMNS})=(
    SELECT {_SIGNATURES} FROM memory_vectors WHERE memory=NEW.memory) WHERE memory=NEW.memory;'''
_CLEAR = f"UPDATE recall_entries SET ({_COLUMNS})=({','.join(['NULL'] * BANDS)}) WHERE memory=OLD.memory;"
_LIVE = '''SELECT m.id AS memory,m.subject,m.perspective FROM memories m
           WHERE m.state='current' AND m.kind='interpretation'
           AND NOT EXISTS(SELECT 1 FROM compact_members cm WHERE cm.memory=m.id)'''
_ADD = 'INSERT INTO recall_entries(memory,subject,perspective) SELECT * FROM recall_live'

# One membership table gates both indexes. The contentless FTS has no second
# copy of the text; the original immutable body is needed to remove postings.
# Index the exact subject/view as a single token so unrelated rows cannot
# consume a posting limit. Recheck authority on the underlying rows at read.
SCHEMA = (
    f'CREATE VIEW recall_live AS {_LIVE}',
    f'''CREATE TABLE recall_entries(memory INTEGER PRIMARY KEY REFERENCES memories,
        subject TEXT NOT NULL,perspective TEXT NOT NULL,{_COLUMNS})''',
    'CREATE INDEX recall_scope ON recall_entries(subject,perspective,memory)',
    *(f'CREATE INDEX recall_band{i} ON recall_entries(subject,perspective,b{i},memory)'
      for i in range(BANDS)),
    "CREATE VIRTUAL TABLE recall_terms USING fts5(body,channel,content='',detail=column)",
    f'''CREATE TRIGGER index_recall AFTER INSERT ON recall_entries BEGIN
        INSERT INTO recall_terms(rowid,body,channel)
        SELECT id,body,hex(subject)||perspective FROM memories WHERE id=NEW.memory;
        {_REFRESH} END''',
    '''CREATE TRIGGER unindex_recall BEFORE DELETE ON recall_entries BEGIN
        INSERT INTO recall_terms(recall_terms,rowid,body,channel)
        SELECT 'delete',id,body,hex(subject)||perspective FROM memories WHERE id=OLD.memory; END''',
    *(f'''CREATE TRIGGER index_vector_{action} AFTER {action} ON memory_vectors BEGIN
          {_REFRESH} END''' for action in ('INSERT','UPDATE')),
    f'CREATE TRIGGER unindex_vector AFTER DELETE ON memory_vectors BEGIN {_CLEAR} END',
    f'''CREATE TRIGGER move_vector AFTER UPDATE OF memory ON memory_vectors
        WHEN OLD.memory!=NEW.memory BEGIN {_CLEAR} END''',
    f'''CREATE TRIGGER index_memory AFTER INSERT ON memories BEGIN {_ADD} WHERE memory=NEW.id; END''',
    '''CREATE TRIGGER unindex_memory BEFORE DELETE ON memories BEGIN
        DELETE FROM recall_entries WHERE memory=OLD.id; END''',
    f'''CREATE TRIGGER change_recall AFTER UPDATE OF state ON memories WHEN NEW.state!=OLD.state BEGIN
        DELETE FROM recall_entries WHERE memory=NEW.id;
        {_ADD} WHERE memory=NEW.id; END''',
    '''CREATE TRIGGER archive_recall AFTER INSERT ON compact_members BEGIN
        DELETE FROM recall_entries WHERE memory=NEW.memory; END''',
    f'''CREATE TRIGGER restore_recall AFTER DELETE ON compact_members BEGIN
        {_ADD} WHERE memory=OLD.memory; END''',
    f'''CREATE TRIGGER move_recall AFTER UPDATE OF memory ON compact_members BEGIN
        DELETE FROM recall_entries WHERE memory=NEW.memory;
        {_ADD} WHERE memory=OLD.memory; END''',
    _ADD,
)


def _semantic(db, scopes, vector):
    # Exact for small sets, including older rows. Never count or enumerate a
    # large scope. For large sets probe each exact bucket and its one-bit
    # neighbours; a collision is only a candidate, never a similarity score.
    ids = set()
    large = []
    for subject, view in scopes:
        rows = db.execute('''SELECT memory FROM recall_entries WHERE subject=? AND perspective=?
                             LIMIT ?''', (subject, view, EXACT + 1)).fetchall()
        if len(rows) <= EXACT:
            ids.update(r[0] for r in rows)
        else:
            large.append((subject, view))
    if large:
        signatures = db.execute(f'SELECT {_SIGNATURES} FROM (SELECT ? embedding,? dimensions)',
                                (sqlite_vec.serialize_float32(vector.values), len(vector.values))).fetchone()
        # Limiting each bucket to recent rows before combining them can hide
        # a perfect old match. Vote across bands first. Read both ends of a
        # crowded posting list; the cap is per scope, not shared across people.
        for subject, view in large:
            votes = {}
            for i, signature in enumerate(signatures):
                statement = f'''SELECT memory FROM recall_entries WHERE subject=? AND perspective=?
                              AND b{i}=? ORDER BY memory '''
                for bit in range(BITS + 1):
                    exact = bit == BITS
                    bucket = signature if exact else signature ^ (1 << bit)
                    args = (subject, view, bucket, 512 if exact else 256)
                    candidates = {r[0] for r in db.execute(statement+'DESC LIMIT ?', args)}
                    if len(candidates) == args[-1]:
                        candidates.update(r[0] for r in db.execute(statement+'ASC LIMIT ?', args))
                    for key in candidates:
                        votes[key] = votes.get(key,0) + (3 if exact else 1)
            ids.update(heapq.nlargest(768, votes, key=lambda k:(votes[k], k)))
    return ids


def _lexical(db, scopes, terms):
    scores = {}
    for term in sorted(terms, key=lambda t: (-len(t), t))[:TERMS]:
        for subject, view in scopes:
            # Both the hex channel and words() tokens are alphanumeric. No
            # raw cue, prefixes, wildcards or user-provided FTS operators.
            channel = subject.encode().hex() + view
            query = f'channel : "{channel}" AND body : "{term}"'
            hits = db.execute('''SELECT rowid FROM recall_terms WHERE recall_terms MATCH ?
                                 ORDER BY rowid DESC LIMIT ?''', (query, POSTINGS)).fetchall()
            for key, in hits:
                scores[key] = scores.get(key, 0) + 1 + 1 / len(hits)
    return scores


def rerank(db, vector, ids):
    # Start with a bounded list. CROSS JOIN fixes the loop
    # order: otherwise SQLite may scan every current memory via memory_events
    # even with a tiny IN-list. Check model identity and norms as in Vector.rank.
    if not ids:
        return []
    if not db.execute("SELECT 1 FROM pragma_function_list WHERE name='vec_version'").fetchone():
        db.enable_load_extension(True)
        try:
            sqlite_vec.load(db)
        finally:
            db.enable_load_extension(False)
    rows = db.execute("""SELECT v.memory,1-vec_distance_cosine(v.embedding,?) AS score
        FROM json_each(?) AS candidate CROSS JOIN memory_vectors v ON v.memory=candidate.value
        CROSS JOIN memories m ON m.id=v.memory WHERE m.state='current' AND v.model=? AND v.revision=?
        AND v.dimensions=? AND typeof(v.embedding)='blob'
        AND abs(vec_distance_L2(v.embedding,zeroblob(4*v.dimensions))-1)<=0.00001
        ORDER BY score DESC,v.memory DESC""", (sqlite_vec.serialize_float32(vector.values),
        json.dumps(list(ids)), vector.model, vector.revision, len(vector.values))).fetchall()
    if len(rows) != len(ids) or any(score is None or not math.isfinite(score) for _, score in rows):
        raise ValueError('Incomplete vector candidates')
    return rows


def ranked(db, scopes, terms, vector, deadline):
    """Return only authorized, live derivatives. Neither channel vetoes the other."""
    if not terms or time.monotonic() >= deadline:
        return []
    lexical = _lexical(db, scopes, terms)
    semantic = {}
    if vector and time.monotonic() < deadline:
        try:
            ids = _semantic(db, scopes, vector) | lexical.keys()
            semantic = {k: score for k, score in rerank(db, vector, ids) if score >= .56}
        except (ValueError, sqlite3.Error, OSError, AttributeError):
            pass  # Revision mismatch, missing vectors, or unavailable extension.
    keys = lexical.keys() | semantic.keys()
    if not keys or time.monotonic() >= deadline:
        return []
    candidates = db.execute('''SELECT m.id,m.kind,m.body,m.subject,m.perspective AS view,
        EXISTS(SELECT 1 FROM compact_members cm WHERE cm.summary=m.id) AS summary
        FROM json_each(?) AS candidate CROSS JOIN memories m ON m.id=candidate.value
        WHERE m.state='current' AND m.kind='interpretation'
        AND NOT EXISTS(SELECT 1 FROM compact_members cm WHERE cm.memory=m.id)''', (json.dumps(list(keys)),))
    rows = {r['id']: dict(r) for r in candidates if (r['subject'], r['view']) in scopes}
    # Take the best keyword hit and the best semantic hit before filling by
    # overlap, cosine and recency. A low cosine must not hide an exact name.
    by_word = sorted(rows, key=lambda k: (lexical.get(k, 0), semantic.get(k, 0), k), reverse=True)
    by_vector = sorted(semantic.keys() & rows.keys(), key=lambda k: (semantic[k], k), reverse=True)
    order = dict.fromkeys(by_word[:1] + by_vector[:1] + by_word)
    return [rows[k] for k in order]
