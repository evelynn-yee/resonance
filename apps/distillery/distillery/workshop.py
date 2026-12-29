"""Editorial decisions, synthetic change feed and deterministic export."""
from .library import *
from difflib import SequenceMatcher
import io,zipfile

class Review(Model):
    kind:Literal['job','example']
    id:str
    decision:Literal['Pending','Approved','Deferred','Rejected']
    edit:str=Field(default='',max_length=6000)
    user:str=Field(default='',max_length=6000)
    assistant:str=Field(default='',max_length=6000)

def invalidate(r,ids):
    for b in r.all('bundle'):
        if ids.intersection(b['examples']):r.put('bundle',b|{'valid':False})

def review(r,q):
    x=r.get(q.kind,q.id)
    check(x['decision']!='Withdrawn','Ineligible')
    changes=dict(decision=q.decision)
    if q.kind=='job':
        check(x['state']=='done' and x['stage'] in ['read','synthesis'] and x['result']['claim'],'No finding')
        changes.update(edit=q.edit.strip())
        if q.decision!='Approved' or changes['edit']!=x.get('edit',''):
            related={x['id']}
            for y in r.all('job'):
                if y['stage']!='critique' and related.intersection(y['parents']):
                    related.add(y['id'])
                    r.put('job',y|{'state':'stale'})
            for ex in r.all('example'):
                if ex['parent'] in related and ex['decision']!='Withdrawn':
                    r.put('example',ex|{'decision':'Stale'})
                    invalidate(r,{ex['id']})
    else:
        check(x['decision']!='Stale' and r.get('job',x['parent'])['decision']=='Approved','Review current reading first')
        check(q.user.strip() and q.assistant.strip(),'Supply both messages')
        changes.update(user=q.user.strip(),assistant=q.assistant.strip())
        if any(x.get(k)!=v for k,v in changes.items()):
            invalidate(r,{x['id']})
            for y in r.all('job'):
                if y['stage']=='critique' and x['id'] in y['parents']:r.put('job',y|{'state':'stale'})
    x.setdefault('history',[]).append({'at':int(time.time()),'before':{k:x.get(k) for k in changes},'after':changes})
    r.put(q.kind,x|changes)

def withdraw(r,sid):
    src=r.get('source',sid)
    r.put('source',src|{'withdrawn':True})
    r.db.execute('delete from originals where id=?',(sid,))
    ids=set()
    for u in r.all('unit'):
        if u['source']==sid:
            ids.add(u['id'])
            u.pop('dialogue',None)
            r.put('unit',u|{'withdrawn':True})
    invalid=set()
    for kind in ('job','example'):
        for x in r.all(kind):
            if ids.intersection(x['units']):
                for k in ('items','result','edit','history','user','assistant'):x.pop(k,None)
                x.update(decision='Withdrawn',state='withdrawn')
                r.put(kind,x)
                if kind=='example':invalid.add(x['id'])
    invalidate(r,invalid)

class Change(Model):
    op:Literal['upsert','withdraw']
    id:str=Field(min_length=1,max_length=80)
    text:str=Field(default='',max_length=10000)
    authorized:bool=False

class Feed(Model):
    synthetic:Literal[True]
    instance:str=Field(min_length=1,max_length=80)
    cursor:int=Field(ge=0)
    changes:list[Change]=Field(min_length=1,max_length=100)

def sync(r,page):
    s=r.settings()
    check(not s['instance'] or s['instance']==page.instance,'Different instance; stop and reconcile')
    signature=digest(page.model_dump())
    if signature==s.get('lastPage'):return {'replayed':True}
    check(page.cursor==s['cursor'],'Stale cursor or missing page')
    for c in page.changes:
        for src in r.all('source'):
            if src['remote']==c.id and not src['withdrawn']:withdraw(r,src['id'])
        if c.op=='upsert':
            check(c.authorized and c.text.strip(),'Missing authorization')
            result=ingest(r,Source(name='Fixture '+c.id,voice='Mira',family='Feed '+c.id,
                format='observation',text=c.text,synthetic=True),remote=c.id)
            check(result['count'],'Duplicate feed item; reconcile')
    r.put('setting',s|dict(instance=page.instance,cursor=s['cursor']+len(page.changes),lastPage=signature))
    return {'applied':len(page.changes)}

def bundle(r,ids):
    check(0<len(ids)<=500 and len(set(ids))==len(ids),'Select 1–500 distinct examples')
    files={'train.jsonl':'','eval.jsonl':''}
    manifest=[]
    synthetic=True
    normalized=[]
    voices=set()
    families={}
    for i in sorted(ids):
        x=r.get('example',i)
        parent=r.get('job',x['parent'])
        check(x['decision']=='Approved' and parent['decision']=='Approved' and parent['state']=='done','Unapproved example or stale parent')
        refs=[]
        for u in x['units']:
            unit=r.get('unit',u)
            src=r.get('source',unit['source'])
            check(not src['withdrawn'] and src['export'],'Missing export grant')
            check(type(src['synthetic']) is bool,'Missing source origin')
            synthetic = synthetic and src['synthetic']
            voices.add(src['voice'])
            split=src['split']
            check(families.setdefault(src['family'],split)==split,'Split leakage')
            refs.append({'source':src['id'],'unit':u,'digest':src['sha256']})
        check(len(voices)==1,'Mixed voices')
        content=x['user']+' '+x['assistant']
        check(not re.search(r'(?i)(sk-[\w-]{12}|password\s*[:=]|[\w.+-]+@[\w.-]+\.\w+|https?://)',content),'Possible private detail; review')
        key=' '.join(content.lower().split())
        for other in normalized:
            matcher=SequenceMatcher(None,key,other)
            check(matcher.quick_ratio()<.91 or matcher.ratio()<.91,'Near duplicate; revise selection')
        normalized.append(key)
        files[split+'.jsonl']+=dump({'messages':[{'role':'user','content':x['user']},{'role':'assistant','content':x['assistant']}]})+'\n'
        manifest.append(dict(example=i,revision=len(x.get('history',[])),split=split,reading=parent['id'],profile=parent['rev'],generator=r.get('job',x['generation'])['rev'],refs=refs))
    meta=dict(synthetic=synthetic,rows=manifest,checksums={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()})
    files['lineage.local.json']=dump(meta)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v.encode())
    ident=digest(meta)
    r.put('bundle',dict(id=ident,examples=sorted(ids),valid=True,synthetic=synthetic))
    return buf.getvalue()
