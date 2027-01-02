"""Owner-only views and commands for the memory-first worker. No inference here."""
import json
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import Field

from . import compaction, diagnostics, episodes, foundations, memory_store as ms, spaces
from .identities import Exact
from .policy import Identifier
from .memory_text import valid_source
from .common import Reject


class Control(Exact):
    generation: int = Field(ge=0)
    action: Literal['pause', 'resume', 'allow', 'allow_episodes', 'stop', 'show', 'hide', 'dream', 'rebuild', 'cancel']


class CompactionSettings(Exact):
    enabled: bool
    trigger: int = Field(ge=3, le=1000000)
    target: int = Field(ge=1, le=999999)
    days: int = Field(ge=0, le=3650)


class CompactionSnapshot(Exact):
    previous: CompactionSettings

    def check(self, db):
        # Compare policy, not changing counts or the unrelated capture generation.
        current = compaction.settings(db)
        if any(current[k] != v for k, v in self.previous.model_dump().items()):
            raise Reject(409, 'Compaction settings changed. Refresh before continuing.')


class Configure(CompactionSnapshot):
    settings: CompactionSettings


class Pin(Exact):
    memory: int = Field(gt=0, lt=2**63)
    pinned: bool
    archived_by: int | None = Field(default=None, gt=0, lt=2**63)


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
    action: Literal['withdraw', 'retry']


def controls(db):
    row = db.execute('''SELECT capture,episodes,recall,generation,dream_request IS NOT NULL requested,
                        CASE WHEN dream_request LIKE 'rebuild:%' THEN 'rebuild'
                             WHEN dream_request IS NOT NULL THEN 'incremental' END dream_mode,
                        paused,last_success FROM notebook,runtime,reflection_clock''').fetchone()
    return dict(row)


def change(db, item):
    state = controls(db)
    action = item.action
    if state['generation'] != item.generation:
        raise Reject(409, 'Controls changed. Refresh before continuing.')
    if action in ('allow', 'allow_episodes', 'dream', 'rebuild') and state['paused']:
        raise Reject(409, 'Resume this notebook first.')
    if action == 'pause':
        db.execute("UPDATE runtime SET paused='operator' WHERE paused IS NULL")
        db.execute('UPDATE notebook SET capture=0,episodes=0,dream_request=NULL')
    elif action == 'resume':
        if state['paused'] != 'operator':
            raise Reject(409, 'No operator pause to release.')
        db.execute('UPDATE runtime SET paused=NULL')
    elif action in ('allow', 'allow_episodes', 'stop'):
        if action != 'stop' and not state['recall']:
            raise Reject(409, 'Capture requires a validated unified lookup.')
        db.execute('UPDATE notebook SET capture=?,episodes=?', (action != 'stop',action == 'allow_episodes'))
    elif action in ('show', 'hide'):
        db.execute('UPDATE notebook SET recall=?,capture=0,episodes=0', (action == 'show',))
    else:
        if bool(state['requested']) == (action != 'cancel'):
            raise Reject(409, 'Dream request changed. Refresh first.')
        request = None if action == 'cancel' else f'{action}:{uuid4().hex}'
        db.execute('UPDATE notebook SET dream_request=?', (request,))
    db.execute('UPDATE notebook SET generation=generation+1')
    return controls(db)


# Raw wording belongs to an explicit owner drill-down, not a paged response.
# Keep the projection narrow in SQL so neither a queue nor a future list can
# accidentally serialize the report or its fingerprint.
EVENT_COLUMNS = '''e.rowid id,e.event,e.observed,e.subject,e.perspective,e.scope,e.replaces,
                   e.state,e.attempts,e.reason,m.id reading'''
EVENT_JOIN = ' FROM experiences e LEFT JOIN memories m ON m.event=e.event'
EVENTS = 'SELECT '+EVENT_COLUMNS+EVENT_JOIN
EVENT_DETAIL = 'SELECT '+EVENT_COLUMNS+',e.source'+EVENT_JOIN
MEMORIES = '''SELECT m.id,m.kind,m.subject,m.perspective,m.event,m.body,m.created,m.salience,m.state,
              EXISTS(SELECT 1 FROM relevance WHERE memory=m.id) assessed,
              v.model,v.revision,v.dimensions,e.rowid receipt,c.summary archived_by,
              EXISTS(SELECT 1 FROM compact_members WHERE summary=m.id) compacted,
              p.memory IS NOT NULL pinned FROM memories m
              LEFT JOIN memory_vectors v ON v.memory=m.id LEFT JOIN experiences e ON m.event=e.event
              LEFT JOIN compact_members c ON c.memory=m.id LEFT JOIN memory_pins p ON p.memory=m.id'''
PAGES = {
    'events': (EVENTS, 'e.rowid', '1'),
    'queue': (EVENTS, 'e.rowid', "e.state IN ('pending','review')"),
    'interpretations': (MEMORIES, 'm.id', "m.kind='interpretation'"),
    'cards': (MEMORIES, 'm.id', "m.kind='card'"),
    'dreams': ('SELECT * FROM dream_runs', 'id', '1'),
}


def expand(db, row):
    record = dict(row)
    if 'kind' in record:
        record['assessed'] = bool(row['assessed'])
        record['compacted'] = bool(row['compacted'])
        record['pinned'] = bool(row['pinned'])
        # A representative is itself an original interpretation. Its group is
        # reversible, not evidence that the representative was derived from it.
        if record['compacted']:
            record['members'] = [r[0] for r in db.execute(
                'SELECT memory FROM compact_members WHERE summary=? ORDER BY memory', (row['id'],))]
        record['sources'] = [r[0] for r in db.execute('SELECT source FROM supports WHERE derived=? ORDER BY source', (row['id'],))]
        record['dependents'] = [r[0] for r in db.execute('SELECT derived FROM supports WHERE source=? ORDER BY derived DESC', (row['id'],))]
        if row['kind'] == 'card':
            record['body'] = json.loads(row['body'])
    elif 'trigger' in record:
        record['cards'] = [r[0] for r in db.execute('SELECT memory FROM dream_cards WHERE run=?', (row['id'],))]
    else:
        if 'source' in record:
            turns = episodes.details(db,record['event'])
            if turns:
                record['exchanges'] = turns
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
    def summary(sid: str, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN')
            counts = dict(db.execute('SELECT state,count(*) FROM experiences GROUP BY state'))
            kinds = dict(db.execute("SELECT kind,count(*) FROM memories WHERE state='current' GROUP BY kind"))
            scope = db.execute('SELECT scope FROM experiences LIMIT 1').fetchone()
            return dict(observer=ms.steward(db), people=spaces.identities(db), controls=controls(db),
                        compaction=compaction.settings(db), health=diagnostics.summary(db, sid),
                        events=counts, current=kinds, scope=scope[0] if scope else None,
                        vectors=db.execute('SELECT count(*) FROM memory_vectors').fetchone()[0])

    @router.get('/foundations')
    def foundation(subject: Identifier, kind: foundations.Kind,
                   before: int = Query(2**63-1, ge=1, le=2**63-1), store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN')
            return foundations.describe(db, subject, kind, before)

    @router.post('/foundations')
    def edit_foundation(item: foundations.Edit, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            foundations.save(db, item)
            return foundations.describe(db, item.subject, item.kind)

    @router.post('/foundations/override')
    def adjust_card(item: foundations.Adjustment, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            foundations.adjust(db, item)
            return foundations.describe(db, item.subject, item.kind)

    @router.get('/records')
    def records(view: str, before: int = Query(0, ge=0, le=2**63-1), subject: str = '',
                perspective: Literal['','self','person','relationship'] = '', current: bool = False,
                membership: Literal['','archived','compacted','pinned'] = '',
                store=Depends(local)):
        if view not in PAGES:
            raise Reject(422,'Unknown notebook view.')
        sql, key, condition = PAGES[view]
        params = []
        if membership:
            if view != 'interpretations':
                raise Reject(422, 'Compaction filter does not match this view.')
            condition += {'archived':' AND m.id IN (SELECT memory FROM compact_members)',
                          'compacted':' AND m.id IN (SELECT summary FROM compact_members)',
                          'pinned':' AND m.id IN (SELECT memory FROM memory_pins)'}[membership]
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
        sql = EVENT_DETAIL+' WHERE e.rowid=?' if kind=='event' else MEMORIES+' WHERE m.id=?'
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

    @router.post('/compaction')
    def configure(item: Configure, store=Depends(local)):
        if item.settings.target >= item.settings.trigger:
            raise Reject(422, 'Target must be below the trigger.')
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            item.check(db)
            compaction.configure(db, **item.settings.model_dump())
            return compaction.settings(db)

    @router.post('/compaction/restore')
    def restore(item: CompactionSnapshot, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            item.check(db)
            return {'restored':compaction.restore(db)}

    @router.post('/compaction/pin')
    def pin(item: Pin, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            # Pinning an archived reading restores it to recall. Require the
            # same representative the owner saw, even if a dream has run since then.
            group = db.execute('SELECT summary FROM compact_members WHERE memory=?', (item.memory,)).fetchone()
            if (group[0] if group else None) != item.archived_by:
                raise Reject(409, 'Reading group changed. Refresh before continuing.')
            try:
                compaction.pin(db, item.memory, item.pinned)
            except ValueError:
                raise Reject(409, 'Only current interpretations can be pinned.') from None
            return {'memory':item.memory, 'pinned':item.pinned}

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
            if ms.retry(store, item.event):
                return {'requeued':True}
        except ValueError:
            pass
        raise Reject(409, 'Not eligible. Refresh and check the current state.')

    app.include_router(router)
