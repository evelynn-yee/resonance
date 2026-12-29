"""Owner-only views and commands for the memory-first worker. No inference here."""
import json
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import Field

from . import memory_store as ms, spaces
from .identities import Exact
from .policy import Identifier
from .memory_text import valid_source
from .processor import Reject


class Control(Exact):
    generation: int = Field(ge=0)
    action: Literal['pause', 'resume', 'allow', 'stop', 'show', 'hide', 'dream', 'cancel']


class Report(Exact):
    event: str = Field(pattern=r'^[0-9a-f]{32}$')
    subject: Identifier
    perspective: Literal['self', 'person', 'relationship']
    scope: Literal['synthetic', 'personal']
    text: str = Field(min_length=1, max_length=800)
    authorized: bool
    replaces: str | None = Field(default=None, min_length=1, max_length=128)


class Resolve(Exact):
    event: str = Field(min_length=1, max_length=128)
    action: Literal['withdraw', 'retry', 'close']


def controls(db):
    row = db.execute('''SELECT capture,recall,generation,dream_request IS NOT NULL requested,
                        paused,last_success FROM notebook,runtime,reflection_clock''').fetchone()
    return dict(row)


def change(db, item):
    state = controls(db)
    action = item.action
    if state['generation'] != item.generation:
        raise Reject(409, 'Controls changed. Refresh before continuing.')
    if action in ('allow', 'dream') and state['paused']:
        raise Reject(409, 'Resume this notebook first.')
    if action == 'pause':
        db.execute("UPDATE runtime SET paused='operator' WHERE paused IS NULL")
        db.execute('UPDATE notebook SET capture=0,dream_request=NULL')
    elif action == 'resume':
        if state['paused'] != 'operator':
            raise Reject(409, 'No operator pause to release.')
        db.execute('UPDATE runtime SET paused=NULL')
    elif action in ('allow', 'stop'):
        if action == 'allow' and not state['recall']:
            raise Reject(409, 'Capture requires a validated unified lookup.')
        db.execute('UPDATE notebook SET capture=?', (action == 'allow',))
    elif action in ('show', 'hide'):
        db.execute('UPDATE notebook SET recall=?,capture=0', (action == 'show',))
    else:
        if state['requested'] == (action == 'dream'):
            raise Reject(409, 'Dream request changed. Refresh first.')
        db.execute('UPDATE notebook SET dream_request=?', (uuid4().hex if action == 'dream' else None,))
    db.execute('UPDATE notebook SET generation=generation+1')
    return controls(db)


EVENTS = '''SELECT e.rowid id,e.event,e.observed,e.subject,e.perspective,e.scope,e.source,e.replaces,
            e.state,e.attempts,e.reason,e.screening,m.id reading,j.state synthesis,j.reason problem,
            j.attempts tries,j.proposal,j.screening checks,j.closed
            FROM experiences e LEFT JOIN memories m ON m.event=e.event
            LEFT JOIN synthesis_jobs j ON j.memory=m.id'''
MEMORIES = '''SELECT m.*,v.model,v.revision,v.dimensions,e.rowid receipt FROM memories m
              LEFT JOIN memory_vectors v ON v.memory=m.id LEFT JOIN experiences e ON m.event=e.event'''
PAGES = {
    'events': (EVENTS, 'e.rowid', '1'),
    'queue': (EVENTS, 'e.rowid', "(e.state IN ('pending','review') OR (m.state='current' AND j.closed=0 AND j.state IN ('pending','review')))"),
    'interpretations': (MEMORIES, 'm.id', "m.kind='interpretation'"),
    'understandings': (MEMORIES, 'm.id', "m.kind='understanding'"),
    'cards': (MEMORIES, 'm.id', "m.kind='card'"),
    'dreams': ('SELECT * FROM dream_runs', 'id', '1'),
}


def expand(db, row):
    record = dict(row)
    if 'kind' in record:
        record['sources'] = [r[0] for r in db.execute('SELECT source FROM supports WHERE derived=? ORDER BY source', (row['id'],))]
        record['dependents'] = [r[0] for r in db.execute('SELECT derived FROM supports WHERE source=? ORDER BY derived DESC', (row['id'],))]
        if row['kind'] == 'card':
            record['body'] = json.loads(row['body'])
    elif 'trigger' in record:
        record['cards'] = [r[0] for r in db.execute('SELECT memory FROM dream_cards WHERE run=?', (row['id'],))]
    else:
        for field in ('screening','checks'):
            if record[field]:
                record[field] = json.loads(record[field])
        record['links'] = [dict(r) for r in db.execute('''SELECT rowid id,event FROM experiences
                           WHERE replaces=? OR event=?''', (row['event'],row['replaces']))]
    return record


def install(app, root, guard):
    @app.get('/notebook', include_in_schema=False)
    def page():
        return FileResponse(Path(__file__).with_name('notebook.html'), headers={
            'Content-Security-Policy': "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            'Referrer-Policy': 'no-referrer'})

    def local(sid: str):
        return spaces.lookup(root, sid)

    router = APIRouter(prefix='/api/v1/spaces/{sid}/notebook', dependencies=[Depends(guard)])

    @router.get('')
    def summary(store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN')
            counts = dict(db.execute('SELECT state,count(*) FROM experiences GROUP BY state'))
            kinds = dict(db.execute("SELECT kind,count(*) FROM memories WHERE state='current' GROUP BY kind"))
            synthesis = dict(db.execute('''SELECT j.state,count(*) FROM synthesis_jobs j JOIN memories m ON m.id=j.memory
                                     WHERE m.state='current' AND j.closed=0 GROUP BY j.state'''))
            scope = db.execute('SELECT scope FROM experiences LIMIT 1').fetchone()
            return dict(observer=ms.steward(db), people=spaces.identities(db), controls=controls(db),
                        events=counts, current=kinds, synthesis=synthesis, scope=scope[0] if scope else None,
                        vectors=db.execute('SELECT count(*) FROM memory_vectors').fetchone()[0])

    @router.get('/records')
    def records(view: str, before: int = Query(0, ge=0, le=2**63-1), subject: str = '',
                perspective: Literal['','self','person','relationship'] = '', current: bool = False,
                store=Depends(local)):
        if view not in PAGES:
            raise Reject(422,'Unknown notebook view.')
        sql, key, condition = PAGES[view]
        params = []
        if before:
            condition += ' AND '+key+'<?'
            params.append(before)
        if view != 'dreams':
            for col, value in (('subject', subject), ('perspective', perspective)):
                if value:
                    condition += ' AND '+key.split('.')[0]+'.'+col+'=?'
                    params.append(value)
            if current and sql == MEMORIES:
                condition += " AND m.state='current'"
        with store.connection() as db:
            db.execute('BEGIN')
            rows = db.execute(f'{sql} WHERE {condition} ORDER BY {key} DESC LIMIT 21', params).fetchall()
            return dict(items=[expand(db,r) for r in rows[:20]], before=rows[19]['id'] if len(rows)>20 else None)

    @router.get('/{kind}/{key}')
    def detail(kind: Literal['memory','event'], key: int, store=Depends(local)):
        sql = EVENTS+' WHERE e.rowid=?' if kind=='event' else MEMORIES+' WHERE m.id=?'
        with store.connection() as db:
            db.execute('BEGIN')
            row = db.execute(sql,(key,)).fetchone() if 0 < key < 2**63 else None
            if not row:
                raise Reject(404,'Record not found.')
            return expand(db,row)

    @router.post('/controls')
    def control(item: Control, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            return change(db, item)

    @router.post('/report')
    def report(item: Report, store=Depends(local)):
        if not valid_source(item.text):
            raise Reject(422, 'Unsupported text. Use original, printable wording without hidden characters or injected context.')
        try:
            if ms.enqueue(store, origin='user' if item.perspective=='person' else 'self', **item.model_dump()):
                return {'event':item.event}
        except ValueError:
            pass
        raise Reject(409,'Not accepted. Check scope, perspective, original receipt, authorization, pause and capacity.')

    @router.post('/resolve')
    def resolve(item: Resolve, store=Depends(local)):
        try:
            if item.action == 'withdraw':
                ms.withdraw(store, item.event)
                return {'withdrawn':True}
            if item.action == 'close':
                with store.connection() as db:
                    if db.execute('''UPDATE synthesis_jobs SET closed=1 WHERE closed=0 AND state='review'
                            AND reason IS NULL AND memory IN (SELECT id FROM memories
                            WHERE event=? AND state='current')''', (item.event,)).rowcount:
                        return {'closed':True}
                raise Reject(409, 'No held pattern to close.')
            if ms.retry(store, item.event):
                return {'requeued':True}
        except ValueError:
            pass
        raise Reject(409, 'Not eligible. Refresh and check the current state.')

    app.include_router(router)
