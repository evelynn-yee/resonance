"""Versioned per-perspective consolidation. Never feed existing cards back to a model."""
import json
import time

from . import memory_store as ms
from .fields import FIELDS
from .processor import now


def _snapshot(db):
    ms.steward(db)
    return [(subject, view, ms.active(db,subject,view), ms.active(db,subject,view,('card',)))
            for subject,view in db.execute('''SELECT DISTINCT subject,perspective FROM memories
                WHERE state='current' AND kind!='card' ORDER BY subject,perspective''')]


def _fields(models, kind, rows, checkpoint):
    items = [dict(id=k,kind=v['kind'],value=v['body']) for k,v in rows.items()]
    groups = models.batches(items) if hasattr(models,'batches') else [items]
    fields = dict.fromkeys(FIELDS[kind])
    citations = {}
    # For very large decks retain the actual citations, not summaries of summaries.
    # Conflicting or oversize proposals across batches become unknown, never last-wins.
    proposals = {}
    for group in groups:
        checkpoint()
        permitted = {item['id'] for item in group}
        for name, (text, refs) in models.dream(kind,group).items():
            if (name not in fields or not refs or not set(refs) <= permitted or len(set(refs)) != len(refs)
                    or text != ' '.join(rows[key]['body'] for key in refs)):
                raise ValueError('Invalid consolidation support')
            proposals.setdefault(name,[]).append((ms.check_text(text),refs))
    for name, candidates in proposals.items():
        if len({s for s,_ in candidates}) == 1:
            fields[name], citations[name] = candidates[0]
    return json.dumps(dict(fields=fields,citations=citations,inputs=list(rows)),
                      ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _record(db, trigger, request, *, revised=None, failure=None):
    key = db.execute("""INSERT INTO dream_runs(finished,trigger,revised,failure) VALUES(?,?,?,?)""",
                     (now(), trigger, revised, failure)).lastrowid
    if request:
        db.execute('UPDATE notebook SET dream_request=NULL WHERE dream_request=?', (request,))
    return key


def consolidate(worker, *, clock=None, request=None):
    trigger = 'requested' if request else 'scheduled' if clock is not None else 'manual'
    try:
        return _commit(worker, clock, trigger, request)
    except Exception as exc:
        # Never log provider responses or the submitted evidence.
        with worker.store.connection() as db:
            _record(db, trigger, request, failure=type(exc).__name__)
        raise


def _commit(worker, clock, trigger, request):
    with worker.store.connection() as db:
        db.execute('BEGIN')
        if db.execute('SELECT paused FROM runtime').fetchone()[0]:
            raise ValueError('Worker paused')
        if request and db.execute('SELECT dream_request FROM notebook').fetchone()[0] != request:
            raise ValueError('Request changed')
        before = _snapshot(db)
    def checkpoint():
        with worker.store.connection() as db:
            db.execute('BEGIN')
            if ms.paused(db) or (request and db.execute('SELECT dream_request FROM notebook').fetchone()[0] != request):
                raise ValueError('Dream cancelled or paused')
            if ms.active(db,subject,view) != rows:
                raise ValueError('Sources changed while dreaming; retry')

    pending = []
    for subject,view,rows,previous in before:
        if previous and json.loads(next(iter(previous.values()))['body'])['inputs'] == list(rows):
            continue
        kind = 'soul' if view == 'self' else view
        body = _fields(worker.models,kind,rows,checkpoint)
        checkpoint()
        vector = worker.vector(ms.searchable('card',body))
        pending.append((subject,view,rows,previous,body,vector))
    with worker.store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if _snapshot(db) != before or db.execute('SELECT paused FROM runtime').fetchone()[0]:
            raise ValueError('Sources changed while dreaming; retry')
        if request and db.execute('SELECT dream_request FROM notebook').fetchone()[0] != request:
            raise ValueError('Request changed')
        run = _record(db, trigger, request, revised=len(pending))
        for subject,view,rows,previous,body,vector in pending:
            ms.retire(db,previous)
            # Keep the entire decision context, even when an item caused abstention.
            card = ms.add(db,subject,view,'card',body,vector,sources=list(rows))
            db.execute('INSERT INTO dream_cards VALUES(?,?)', (run,card))
        db.execute('UPDATE reflection_clock SET last_success=?',(time.time() if clock is None else clock,))
    return len(pending)


def due(worker, clock):
    with worker.store.connection() as db:
        last = db.execute('SELECT last_success FROM reflection_clock').fetchone()[0]
        request = db.execute('SELECT dream_request FROM notebook').fetchone()[0]
        if (not request and (not worker.interval or clock < last + worker.interval)):
            return 0
        if (db.execute('SELECT paused FROM runtime').fetchone()[0]
                or db.execute("SELECT 1 FROM synthesis_jobs WHERE state='pending'").fetchone()
                or db.execute("SELECT 1 FROM experiences WHERE state='pending'").fetchone()):
            return 0
    return consolidate(worker, clock=clock, request=request)
