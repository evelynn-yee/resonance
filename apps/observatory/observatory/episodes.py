"""Private exchanges -> disjoint episodes -> separately screened perspectives.

Only the bound writer can insert an exchange. No model or embedding on that
path. The worker never loads an old card, a past interpretation or another
thread when deciding whether to join turns.
"""
import hashlib
import json
import math
import time

from . import memory_store as ms
from .memory_text import valid_source
from .processor import now

WINDOW = 8
IDLE = 120
VIEWS = ('person', 'self', 'relationship')


def capture(store, item, subject, scope, generation):
    if (not valid_source(item.text) or not item.reply.strip() or
            not all(c.isprintable() or c in '\n\r\t' for c in item.reply)):
        return False
    # A binding includes both link revisions and the control generation. A
    # relink must not quietly continue an old conversation with a new speaker.
    thread = hashlib.sha256((item.binding + item.thread).encode()).hexdigest()
    digest = hashlib.sha256(json.dumps([thread, subject, scope, item.text, item.reply]).encode()).hexdigest()
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if (ms.paused(db) or ms.steward(db) == subject or not db.execute(
                'SELECT 1 FROM notebook WHERE capture=1 AND episodes=1 AND recall=1 AND generation=?', (generation,)).fetchone()
                or db.execute('SELECT 1 FROM experiences WHERE scope!=? LIMIT 1', (scope,)).fetchone()):
            return False
        old = db.execute('SELECT state,fingerprint FROM experiences WHERE event=?', (item.event,)).fetchone()
        if old:
            return old['state'] != 'withdrawn' and old['fingerprint'] == digest
        if db.execute("SELECT count(*) FROM experiences WHERE state='pending'").fetchone()[0] >= 128:
            return False
        db.execute('''INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,state)
                      VALUES(?,?,'person',?,?,?,?,'pending')''', (item.event, subject, scope, now(), item.text, digest))
        db.execute('INSERT INTO exchanges(event,thread,reply,arrived) VALUES(?,?,?,?)',
                   (item.event, thread, item.reply, time.time()))
    return True


def window(db, row, flush):
    first = db.execute('SELECT * FROM exchanges WHERE event=?', (row['event'],)).fetchone()
    if not first:
        return None  # Standard human-only or manual receipt.
    turns = []
    for r in db.execute('''SELECT e.event,e.source human,x.reply assistant,x.arrived
          FROM exchanges x JOIN experiences e ON e.event=x.event
          WHERE e.subject=? AND x.thread=? AND e.scope=? AND e.state='pending'
          ORDER BY e.rowid LIMIT ?''', (row['subject'], first['thread'], row['scope'], WINDOW)):
        if turns and r['arrived'] - turns[-1]['arrived'] >= IDLE:
            break
        turns.append(dict(r))
    else:
        if (not flush and len(turns) < WINDOW and time.time() - turns[-1]['arrived'] < IDLE
                and not db.execute('SELECT dream_request FROM notebook').fetchone()[0]):
            return []
    return turns


def _exchange(turn):
    return {side: turn[side] for side in ('human','assistant')}


def select(worker, turns, check):
    """Resolve one thread of discussion, leaving unrelated turns in the queue.

    Embeddings shortlist plausible returns across interruptions, never decide
    membership. Consecutive turns are always considered. Stop before truncating.
    """
    items = [_exchange(turns[0])]
    members = [turns[0]]
    if len(turns) == 1:
        return members, items
    check()
    vectors = worker.embedder.embed([r['human'] for r in turns])
    related = sorted(range(1,len(turns)),key=lambda i: math.fsum(
        a*b for a,b in zip(vectors[0],vectors[i],strict=True)), reverse=True)[:3]
    last = 0
    for i in range(1,len(turns)):
        if i != last + 1 and i not in related:
            continue
        turn = _exchange(turns[i])
        if not worker.models.fits_episode(items + [turn]):
            continue
        check()
        if worker.models.continues(items, turn, check):
            members.append(turns[i])
            items.append(turn)
            last = i
    return members, items


def process(worker, row, turns):
    from .learning import Interrupted
    def check():
        with worker.store.connection() as db:
            require(db)

    def require(db):
        n = db.execute('''SELECT count(*) FROM experiences WHERE state='pending'
            AND event IN (SELECT value FROM json_each(?))''', (json.dumps([r['event'] for r in turns]),)).fetchone()[0]
        if n != len(turns) or ms.paused(db):
            raise Interrupted

    members, items = select(worker, turns, check)
    readings = []
    for view in VIEWS:
        check()
        text = worker.models.episode(items, view, check)
        if text is None:
            readings.append((view, None, 'abstained', None))
            continue
        ms.check_text(text)
        check()
        decision = worker.models.assess_episode(items, view, text, check)
        if decision not in ('keep','review'):
            raise ValueError('Unknown episode decision')
        check()
        vector = worker.vector(text) if decision == 'keep' else None
        readings.append((view, text, 'kept' if vector else 'review', vector))

    root = row['event']
    with worker.store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        require(db)
        for member in members:
            db.execute('UPDATE exchanges SET episode=? WHERE event=?', (root, member['event']))
            db.execute("UPDATE experiences SET state='grouped',reason=NULL WHERE event=?", (member['event'],))
        for view, text, state, vector in readings:
            event = f'episode:{root}:{view}'
            subject = ms.steward(db) if view == 'self' else row['subject']
            # Never copy the conversation into three purported self-reports.
            db.execute('''INSERT INTO experiences(event,subject,perspective,scope,observed,fingerprint,state)
                       VALUES(?,?,?,?,?,?,?)''', (event, subject, view, row['scope'], row['observed'],
                                                  hashlib.sha256(event.encode()).hexdigest(), state))
            db.execute('INSERT INTO episode_views VALUES(?,?)', (event, root))
            if text is not None:
                ms.add(db,subject,view,'interpretation',text,vector,event=event,
                       state='current' if vector else 'review')


def details(db, event):
    root = ms.episode_root(db,event)
    if root:
        return [dict(r) for r in db.execute('''SELECT e.rowid id,e.source human,x.reply assistant
                FROM experiences e JOIN exchanges x USING(event) WHERE x.episode=? ORDER BY e.rowid''',(root,))]
    return [dict(r) for r in db.execute('''SELECT e.rowid id,e.source human,x.reply assistant
            FROM experiences e JOIN exchanges x USING(event) WHERE x.event=?''',(event,))]


def verify(db):
    """Check membership and retirement without loading any dialogue."""
    bad_exchange = db.execute('''SELECT 1 FROM exchanges x JOIN experiences e USING(event)
        LEFT JOIN exchanges root ON root.event=x.episode LEFT JOIN experiences r ON r.event=x.episode
        WHERE (e.state='withdrawn')!=(x.reply IS NULL) OR (e.state='withdrawn')!=(e.source IS NULL)
        OR e.perspective!='person' OR (x.episode IS NULL AND e.state NOT IN ('pending','review','withdrawn'))
        OR (x.episode IS NOT NULL AND (root.episode IS NOT x.episode OR root.thread!=x.thread
            OR e.subject!=r.subject OR e.scope!=r.scope OR e.state!=r.state OR e.state NOT IN ('grouped','withdrawn')))
        LIMIT 1''').fetchone()
    bad_count = db.execute('''SELECT 1 FROM exchanges x LEFT JOIN episode_views v ON v.episode=x.event
        LEFT JOIN experiences e ON e.event=v.event WHERE x.event=x.episode
        GROUP BY x.event HAVING count(DISTINCT e.perspective)!=3 OR count(v.event)!=3 LIMIT 1''').fetchone()
    bad_view = db.execute('''SELECT 1 FROM episode_views v JOIN experiences e ON e.event=v.event
        JOIN experiences r ON r.event=v.episode JOIN exchanges x ON x.event=v.episode
        LEFT JOIN memories m ON m.event=e.event
        WHERE x.episode IS NOT x.event OR e.scope!=r.scope OR e.source IS NOT NULL
        OR e.event!='episode:'||v.episode||':'||e.perspective
        OR e.subject IS NOT CASE WHEN e.perspective='self' THEN (SELECT agent FROM steward) ELSE r.subject END
        OR (e.state='withdrawn')!=(r.state='withdrawn') OR (e.state='withdrawn' AND m.state='current')
        OR (e.state='abstained' AND m.id IS NOT NULL) OR (e.state='kept' AND m.state IS NOT 'current')
        OR (e.state='review' AND m.state IS NOT 'review') OR e.state NOT IN ('withdrawn','abstained','kept','review')
        LIMIT 1''').fetchone()
    if bad_exchange or bad_count or bad_view:
        raise RuntimeError('Broken conversation episode lineage')
