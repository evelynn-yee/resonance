"""Reversible recall membership. Never replace an observation or create evidence."""
import math
import struct
from datetime import UTC, datetime, timedelta

from . import memory_store as ms

# Soft limits, not quotas. Keep expansion cheap even for a very common topic.
WINDOW = 256
MAX_ARCHIVED = 128
MAX_MEMBERS = 20
MIN_COSINE = .80
PROTECT_AT = 60


def settings(db):
    enabled, trigger, target, days = db.execute(
        'SELECT enabled,threshold,target,days FROM lifecycle').fetchone()
    archived, representatives = db.execute(
        'SELECT count(*),count(DISTINCT summary) FROM compact_members').fetchone()
    return dict(enabled=bool(enabled), trigger=trigger, target=target, days=days,
                archived=archived, representatives=representatives,
                pinned=db.execute('SELECT count(*) FROM memory_pins').fetchone()[0])


def configure(db, *, enabled, trigger, target, days):
    ms.steward(db)
    if (type(enabled) is not bool or not all(type(x) is int for x in (trigger, target, days))
            or not 1 <= target < trigger or not 3 <= trigger <= 1000000 or not 0 <= days <= 3650):
        raise ValueError('Invalid lifecycle settings')
    db.execute('UPDATE lifecycle SET reducing=0,enabled=?,threshold=?,target=?,days=?',
               (enabled, trigger, target, days))


def restore(db):
    ms.steward(db)
    count = db.execute('DELETE FROM compact_members').rowcount
    db.execute('UPDATE lifecycle SET reducing=0,enabled=0')
    return count


def pin(db, memory, pinned):
    ms.steward(db)
    if (type(memory) is not int or type(pinned) is not bool or not 0 < memory < 2**63 or
            not db.execute("""SELECT 1 FROM memories WHERE id=? AND kind='interpretation'
                AND state='current'""", (memory,)).fetchone()):
        raise ValueError('Expected a current interpretation')
    if pinned:
        db.execute('DELETE FROM compact_members WHERE memory=?', (memory,))
        db.execute('INSERT OR IGNORE INTO memory_pins VALUES(?)', (memory,))
    else:
        db.execute('DELETE FROM memory_pins WHERE memory=?', (memory,))


# Both endpoints must still describe the same scope. A representative must be
# visible itself: a nearest-neighbour chain is not evidence of transitive fit.
_SAME_SCOPE = """m.id!=u.id AND m.state='current' AND u.state='current'
    AND m.kind='interpretation' AND u.kind='interpretation'
    AND m.subject=u.subject AND m.perspective=u.perspective AND e.scope=f.scope
    AND e.subject=m.subject AND e.perspective=m.perspective AND e.state='kept'
    AND f.subject=u.subject AND f.perspective=u.perspective AND f.state='kept'
    AND NOT EXISTS (SELECT 1 FROM compact_members WHERE memory=u.id)"""


def expand(db, summary_id, cue):
    """After an authorized representative hit, return only matching interpretations."""
    from .linked import words
    terms = words(cue) - {'remember','which','detail','details','tell','more','exactly','did','had','about'}
    if not terms:
        return []
    rows = db.execute(f"""SELECT m.id,m.kind,m.body,m.perspective AS view FROM compact_members c
        JOIN memories m ON m.id=c.memory JOIN memories u ON u.id=c.summary
        JOIN experiences e ON e.event=m.event JOIN experiences f ON f.event=u.event
        WHERE c.summary=? AND {_SAME_SCOPE}""", (summary_id,))
    hits = [(len(terms & words(r['body'])), r['id'], dict(r)) for r in rows]
    return [item for score, _, item in sorted(hits, reverse=True) if score][:2]


def _close(dims, a, b):
    # Stored vectors are normalized float32. Reject bad lengths, NaNs and
    # unnormalized inputs rather than turning an inflated dot product into a hit.
    if (type(dims) is not int or not 2 <= dims <= 4096 or
            not all(isinstance(v, bytes) and len(v) == 4*dims for v in (a, b))):
        return False
    left, right = (struct.unpack(f'{dims}f', v) for v in (a, b))
    return (all(math.isclose(math.hypot(*v), 1., abs_tol=1e-5) for v in (left, right))
            and math.sumprod(left, right) >= MIN_COSINE)


def _pairs(db, oldest, *, archived):
    # Re-check the nearest member of the assessed neighbourhood. Do not
    # substitute an arbitrary active neighbour when that one disappears.
    source = ('compact_members c JOIN relevance r ON r.memory=c.memory AND r.representative=c.summary'
              if archived else 'relevance r')
    selection = '' if archived else f'''AND NOT EXISTS (SELECT 1 FROM compact_members WHERE memory=m.id)
        AND (SELECT count(*) FROM compact_members WHERE summary=u.id) < {MAX_MEMBERS}
        ORDER BY m.salience,e.observed,m.id LIMIT {WINDOW}'''
    rows = db.execute(f"""SELECT m.id,u.id,v.dimensions,v.embedding,w.embedding FROM {source}
        JOIN memories m ON m.id=r.memory JOIN memories u ON u.id=r.representative
        JOIN experiences e ON e.event=m.event JOIN experiences f ON f.event=u.event
        JOIN memory_vectors v ON v.memory=m.id JOIN memory_vectors w ON w.memory=u.id
        WHERE {_SAME_SCOPE} AND e.replaces IS NULL
        AND r.redundant=1 AND m.salience < ? AND m.salience <= u.salience
        AND (? IS NULL OR julianday(e.observed) <= julianday(?))
        AND v.model=w.model AND v.revision=w.revision AND v.dimensions=w.dimensions
        AND NOT EXISTS (SELECT 1 FROM memory_pins WHERE memory=m.id)
        AND NOT EXISTS (SELECT 1 FROM compact_members WHERE summary=m.id)
        {selection}""", (PROTECT_AT, oldest, oldest))
    for memory, representative, dims, a, b in rows:
        if _close(dims, a, b):
            yield memory, representative


def _stale(db, oldest=None):
    previous = {r[0] for r in db.execute('SELECT memory FROM compact_members')}
    if previous:
        previous.difference_update(memory for memory, _ in _pairs(db, oldest, archived=True))
    return previous


def compact(db):
    """Apply inside the dream transaction, after scoring and card creation."""
    enabled, reducing, trigger, target, days = db.execute(
        'SELECT enabled,reducing,threshold,target,days FROM lifecycle').fetchone()
    oldest = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    # Even below target or with new compaction disabled, a revised score can
    # withdraw permission to hide a detail. Leave it visible for this pass.
    reopened = _stale(db, oldest)
    db.executemany('DELETE FROM compact_members WHERE memory=?', [(k,) for k in reopened])
    if not enabled:
        return 0
    active = db.execute('SELECT count(*) FROM recall_entries').fetchone()[0]
    reducing = active > (target if reducing else trigger)
    links = []
    if reducing:
        # Edges in this batch must not turn an earlier choice into a chain,
        # even for mutual nearest neighbours. Don't modify an open SELECT.
        hidden, roots = set(), {}
        for memory, representative in _pairs(db, oldest, archived=False):
            if memory in reopened or memory in roots or representative in hidden:
                continue
            if representative not in roots:
                roots[representative] = db.execute('SELECT count(*) FROM compact_members WHERE summary=?',
                                                   (representative,)).fetchone()[0]
            if roots[representative] >= MAX_MEMBERS:
                continue
            links.append((memory, representative))
            roots[representative] += 1
            hidden.add(memory)
            if len(links) >= min(MAX_ARCHIVED, active-target):
                break
        db.executemany('INSERT INTO compact_members(memory,summary) VALUES(?,?)', links)
    db.execute('UPDATE lifecycle SET reducing=?', (reducing and active-len(links) > target,))
    return len(links)


def verify(db):
    # Read-only, including on stopped mounts. A newly configured age floor
    # takes effect at the next dream, so it isn't an integrity constraint.
    for query in (
        'SELECT * FROM recall_live EXCEPT SELECT memory,subject,perspective FROM recall_entries',
        'SELECT memory,subject,perspective FROM recall_entries EXCEPT SELECT * FROM recall_live',
        'SELECT memory FROM recall_entries EXCEPT SELECT rowid FROM recall_terms',
        'SELECT rowid FROM recall_terms EXCEPT SELECT memory FROM recall_entries',
        """SELECT 1 FROM memory_pins p LEFT JOIN memories m ON m.id=p.memory
            WHERE m.id IS NULL OR m.kind!='interpretation' OR m.state!='current'""",
    ):
        if db.execute(query+' LIMIT 1').fetchone():
            raise ValueError('Inconsistent searchable membership')
    if _stale(db):
        raise ValueError('Inconsistent archive membership')
