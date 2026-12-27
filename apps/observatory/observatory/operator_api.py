"""Owner-only synthetic laboratory. No live conversation or policy import."""
import json
import os
import tempfile
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from pydantic import Field

from . import llama as L
from .policy import Candidate, Strict, Score, _unique
from .processor import Reject, now
from .fixtures import EXAMPLES, REVISION


class Input(Candidate):
    case: None = None
    sample: L.Evidence


class Trial(Strict):
    profile: L.Profile
    sample: L.Evidence | None = None
    case: int | None = Field(default=None,ge=1,le=18)
    compare: bool = False


class Resolution(Strict):
    disposition: Literal['accept','dismiss','investigate']
    note: str = Field(min_length=1,max_length=500)


def access(p):
    allowed=os.getenv('LLAMA_ORIGIN','').strip()
    if allowed and allowed.rstrip('/')!=p.url:
        raise Reject(403,'Server must match the configured LLAMA_ORIGIN')


def checked(store,rev):
    try:
        p=L.load(store,rev)
    except (OSError, ValueError):
        raise Reject(409,'Snapshot missing or edited. Restore it or activate another revision.') from None
    access(p)
    return p


def run(p,sample,*,blind=False):
    access(p)
    r=L.score(p,sample,blind=blind,has_prior=bool(sample.prior))
    d=r.decision
    score=d.score
    if d.action=='PASS':
        keys=L.mapping(p)
        values=L.flatten(json.loads(r.raw,object_pairs_hook=_unique))
        score=Score.model_validate({k:values[v] for k,v in keys.items()})
    return dict(decision=d.action, rule=d.rule, valid=bool(score), score=score,
                raw=r.raw, ms=r.ms, model=p.model, mode=p.mode)


def verify(p):
    access(p)
    try:
        L.compatible(p)
    except (TypeError,ValueError):
        raise Reject(422,'Output fields must map exactly to the seven ratings, flags and reason.') from None
    with L.LOCK:
        L.probe(p)
        result=run(p,L.Evidence(evidence=EXAMPLES[0].evidence))
        if not result['valid']:
            raise Reject(422,'Validation failed: '+result['rule'])
        return result


def runtime(store):
    with store.connection() as db:
        return dict(db.execute('SELECT active,paused FROM runtime').fetchone())


def install(app,processor,guard):
    store=processor.store
    router=APIRouter(prefix='/api/v1')
    write=[Depends(guard)]
    draft=store.config/'draft.json'

    @app.exception_handler(L.Failure)
    async def failure(req,err):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'llama.cpp: '+str(err)},status_code=502)

    @router.get('/workspace')
    def workspace():
        state=runtime(store)
        template=L.Profile(url=os.getenv('LLAMA_ORIGIN') or 'http://llama-server:8080',model='select-model')
        state.update(template=template, draft=None, profile=None, warnings=[],
                     examples=[e.evidence for e in EXAMPLES])
        if draft.exists():
            try:
                state['draft']=L.Profile.model_validate_json(draft.read_bytes())
            except (ValueError,OSError):
                state['warnings'].append('Invalid draft.json; check the file before saving.')
        if state['active']:
            try:
                state['profile']=checked(store,state['active'])
            except Reject as e:
                state['warnings'].append(e.reason)
        with store.connection() as db:
            state['history']=[dict(x) for x in db.execute(
                'SELECT revision,max(created) AS created FROM activations GROUP BY revision ORDER BY created DESC')]
            state['last']=[dict(x) for x in db.execute(
                'SELECT j.id,j.decision,j.rule,a.latency_ms,a.model FROM jobs j LEFT JOIN attempts a ON '
                'a.id=(SELECT max(id) FROM attempts WHERE job_id=j.id) WHERE j.finished IS NOT NULL ORDER BY j.finished DESC LIMIT 5')]
        return state

    @router.get('/profiles/{rev}')
    def profile(rev:str):
        return checked(store,rev)

    @router.post('/draft',dependencies=write)
    def save(p:L.Profile):
        with tempfile.NamedTemporaryFile(dir=store.config,delete=False) as f:
            f.write(p.model_dump_json(indent=2).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,draft)
        return {'saved':True}

    @router.post('/models',dependencies=write)
    def models(p:L.Profile):
        access(p)
        return L.discover(p)

    @router.post('/validate',dependencies=write)
    def validate(p:L.Profile):
        return verify(p)

    def activate(p):
        verify(p)
        rev=L.snapshot(store,p)
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO activations(revision,created) VALUES(?,?)',(rev,now()))
            db.execute('UPDATE runtime SET active=?',(rev,))
        return {'revision':rev}

    @router.post('/activate',dependencies=write)
    def promote(p:L.Profile):
        return activate(p)

    @router.post('/rollback/{rev}',dependencies=write)
    def rollback(rev:str):
        return activate(checked(store,rev))

    @router.post('/queue/{action}',dependencies=write)
    def pause(action:Literal['pause','resume']):
        if action=='resume':
            verify(checked(store,runtime(store)['active']))
        with store.connection() as db:
            db.execute('UPDATE runtime SET paused=?',('operator' if action=='pause' else None,))
        processor.wake.set()
        return runtime(store)

    @router.post('/bench',dependencies=write)
    def bench(t:Trial):
        if bool(t.case)==bool(t.sample):
            raise Reject(422,'Choose one synthetic example or observation.')
        sample=t.sample
        if t.case:
            e=EXAMPLES[t.case-1]
            sample=L.Evidence(evidence=e.evidence,prior=e.prior,verified_f=e.recurrence)
        with L.LOCK:
            results={'draft':run(t.profile,sample,blind=bool(t.case))}
            if t.compare:
                current=checked(store,runtime(store)['active'])
                results['active']=run(current,sample,blind=bool(t.case))
        return results

    @app.post('/api/v1/intake',status_code=202,dependencies=write)
    def intake(item:Input):
        if item.veto or not item.authorized:
            raise Reject(403,'Not authorized')
        base=Candidate.model_validate(item.model_dump(exclude={'sample'}))
        if item.duplicate_of:
            raise Reject(422,'Use a link, not a scored submission, for a duplicate.')
        rev=runtime(store)['active']
        checked(store,rev)
        return {'id':processor.submit(base,sample=item.sample,revision=rev)}

    @router.post('/review/{job_id}',dependencies=write)
    def resolve(job_id:str,r:Resolution):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute("SELECT 1 FROM jobs WHERE id=? AND decision IN ('REVIEW','PROTECT')",
                              (job_id,)).fetchone():
                raise Reject(409,'Not a reviewable job')
            if not db.execute('INSERT OR IGNORE INTO resolutions VALUES(?,?,?,?)',
                              (job_id,r.disposition,r.note,now())).rowcount:
                raise Reject(409,'Already reviewed')
        return processor.job(job_id)

    @router.post('/retry/{job_id}',dependencies=write,status_code=202)
    def retry(job_id:str):
        j=processor.job(job_id)
        if 'review' not in j or j['revision']==REVISION or 'resolution' in j:
            raise Reject(409,'Choose an unresolved live review.')
        rev=runtime(store)['active']
        checked(store,rev)
        r=j['review']
        sample=L.Evidence(evidence=r['evidence'],prior=r['prior_evidence'], verified_f=r['verified_f'])
        item=Candidate(event_id=j['event_id'],candidate_id=uuid4().hex,case=None,
            origin=j['origin'],parent=next((l['target'] for l in j['links'] if l['relation']=='parent'),None),
            scope='synthetic',authorized=True,veto=False)
        return {'id':processor.submit(item,sample=sample,revision=rev,retry_of=job_id)}

    @router.get('/inbox')
    def inbox(q:str='',decision:str='',origin:str='',revision:str='',day:str='',
              offset:int=Query(0,ge=0)):
        clauses=[]
        args=[]
        for field,value in [('j.origin',origin),('j.revision',revision),('substr(j.created,1,10)',day)]:
            if value:
                clauses.append(field+'=?')
                args.append(value)
        if decision=='open':
            clauses.append("j.decision IN ('REVIEW','PROTECT') AND h.job_id IS NULL")
        elif decision:
            clauses.append('j.decision=?')
            args.append(decision)
        if q:
            clauses.append("instr(lower(coalesce(r.evidence,v.evidence,'')||j.id||j.event_id),lower(?))>0")
            args.append(q)
        with store.connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT j.id,j.created,j.decision,j.state,j.origin,j.revision,j.rule,h.disposition,"
                "coalesce(r.evidence,v.evidence) AS evidence FROM jobs j "
                "LEFT JOIN records r ON j.id=r.job_id LEFT JOIN reviews v ON j.id=v.job_id "
                "LEFT JOIN resolutions h ON h.job_id=j.id WHERE "+(' AND '.join(clauses) or '1')+
                " ORDER BY j.created DESC LIMIT 25 OFFSET ?",[*args,offset])]
    app.include_router(router)
