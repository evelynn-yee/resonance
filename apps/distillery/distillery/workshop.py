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

# Mirror Forge's import limits without requiring Forge at runtime. The sibling
# round-trip tests exercise both validators against the same examples.
MAX_ZIP = 16 * 1024**2
_JSONL_ESCAPES = str.maketrans({'\x85':r'\u0085','\u2028':r'\u2028','\u2029':r'\u2029'})

def _message_line(x,prompts):
    messages=[]
    for role in ('user','assistant'):
        text=x.get(role)
        check(type(text) is str and 0<len(text.strip())<=32000,'Supply 1–32000 characters per message')
        check(not re.search(r'<\||\|>|<think>|</think>',text),'Remove control tokens')
        messages.append(dict(role=role,content=text))
    prompt=' '.join(x['user'].casefold().split())
    check(prompt not in prompts,'Repeated prompt; select one example per prompt')
    prompts.add(prompt)
    # Forge reads JSONL with str.splitlines(), which also splits on NEL, LS and PS.
    return (dump({'messages':messages}).translate(_JSONL_ESCAPES)+'\n').encode()

def _check_size(files):
    check(sum(map(len,files.values()))<=MAX_ZIP,'Dataset exceeds 16 MiB; select fewer examples')

def bundle(r,ids):
    check(type(ids) is list and 0<len(ids)<=500 and all(type(i) is str and i for i in ids)
          and len(set(ids))==len(ids),'Select 1–500 distinct examples')
    files={'train.jsonl':bytearray(),'eval.jsonl':bytearray()}
    manifest=[]
    synthetic=True
    normalized=[]
    prompts=set()
    voices=set()
    splits={}
    for i in sorted(ids):
        x=r.get('example',i)
        parent=r.get('job',x['parent'])
        check(x['decision']=='Approved' and parent['decision']=='Approved' and parent['state']=='done','Unapproved example or stale parent')
        check(type(x.get('units')) is list and x['units'],'Missing source references')
        refs=[]
        split=None
        for u in x['units']:
            unit=r.get('unit',u)
            src=r.get('source',unit['source'])
            check(not unit.get('withdrawn') and not src['withdrawn'] and src['export'],'Missing export grant')
            check(type(src.get('synthetic')) is bool,'Missing source origin')
            synthetic = synthetic and src['synthetic']
            voices.add(src['voice'])
            if split is None:
                split=src.get('split')
                check(split in ('train','eval'),'Expected train or eval split')
            check(src.get('split')==split and unit.get('split',split)==split,'Mixed source splits in example')
            for field in ('family','id','sha256'):
                value=src.get(field)
                check(type(value) is str and value,'Missing source lineage')
                check(splits.setdefault((field,value),split)==split,'Source leakage across splits')
            refs.append({'source':src['id'],'unit':u,'digest':src['sha256']})
        check(len(voices)==1,'Mixed voices')
        files[split+'.jsonl'].extend(_message_line(x,prompts))
        _check_size(files)
        content=x['user']+' '+x['assistant']
        check(not re.search(r'(?i)(sk-[\w-]{12}|password\s*[:=]|(?<![\w.+-])[\w.+-]+@[\w.-]+\.\w+|https?://)',content),'Possible private detail; review')
        normalized.append(' '.join(content.lower().split()))
        manifest.append(dict(example=i,revision=len(x.get('history',[])),split=split,reading=parent['id'],profile=parent['rev'],generator=r.get('job',x['generation'])['rev'],refs=refs))
    check(files['train.jsonl'],'Include at least one training example')
    meta=dict(synthetic=synthetic,rows=manifest,checksums={k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
    files['lineage.local.json']=dump(meta).encode()
    _check_size(files)
    for index,key in enumerate(normalized):
        for other in normalized[:index]:
            matcher=SequenceMatcher(None,key,other)
            check(matcher.quick_ratio()<.91 or matcher.ratio()<.91,'Near duplicate; revise selection')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v)
    check(buf.tell()<=MAX_ZIP,'ZIP exceeds 16 MiB; select fewer examples')
    ident=hashlib.sha256(files['lineage.local.json']).hexdigest()
    r.put('bundle',dict(id=ident,examples=sorted(ids),valid=True,synthetic=synthetic))
    return buf.getvalue()
