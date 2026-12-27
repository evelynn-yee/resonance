"""Single owner, single process. Network IO never runs under the store lock."""
import json, sqlite3, time, secrets, hashlib, threading, re, os
from pathlib import Path
from contextlib import contextmanager
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()

def uid():
    return secrets.token_hex(10)

class Invalid(Exception): pass

def check(ok, msg):
    if not ok:
        raise Invalid(msg)

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class Store:
    def __init__(self, root, config):
        self.lock=threading.RLock()
        for path in [root, config]:
            path.mkdir(exist_ok=True, parents=True)
            probe=path/uid()
            probe.touch()
            probe.unlink()
        self.file=root/'distillery.db'
        self.config=config
        with sqlite3.connect(self.file) as db:
            check(db.execute("pragma user_version").fetchone()[0] in (0,1),'Unknown database version')
            db.execute("pragma journal_mode=WAL")
            db.executescript("""
              CREATE TABLE IF NOT EXISTS objects (
                kind TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL,
                PRIMARY KEY(kind,id));
              CREATE TABLE IF NOT EXISTS originals (
                id TEXT PRIMARY KEY, bytes BLOB NOT NULL);
              PRAGMA user_version=1;
            """)
        db.close()

    @contextmanager
    def tx(self):
        with self.lock:
            db=sqlite3.connect(self.file,timeout=5)
            try:
                with db:
                    db.execute('begin immediate')
                    yield Repo(db)
            finally:
                db.close()

class Repo:
    def __init__(self,db): self.db=db
    def all(self,k):
        return [json.loads(r[0]) for r in self.db.execute('select body from objects where kind=? order by rowid',(k,))]
    def get(self,k,i,required=True):
        row=self.db.execute('select body from objects where kind=? and id=?',(k,i)).fetchone()
        if row: return json.loads(row[0])
        check(not required,'Unknown '+k)
    def put(self,k,x):
        x.setdefault('id',uid())
        x.setdefault('at',int(time.time()))
        self.db.execute('insert into objects values(?,?,?) on conflict(kind,id) do update set body=excluded.body',(k,x['id'],dump(x)))
        return x
    def settings(self):
        return self.get('setting','main',False) or dict(id='main',paused=False,active={},spent=0,instance='',cursor=0)
    def text(self,u):
        if 'dialogue' in u: return u['dialogue']
        raw=self.db.execute('select substr(bytes,?,?) from originals where id=?',
           (u['start']+1,u['end']-u['start'],u['source'])).fetchone()
        check(raw,'Original unavailable')
        return raw[0].decode()

class Source(Model):
    name:str=Field(min_length=1,max_length=100)
    voice:str=Field(min_length=1,max_length=64)
    family:str=Field(min_length=1,max_length=100)
    format:Literal['fiction','rp','discord','jsonl','observation']
    text:str=Field(min_length=1,max_length=500000)
    synthetic:Literal[True]
    cloud:bool=False
    export:bool=False
    split:Literal['train','eval']='train'

def parse(s):
    check(s.voice.strip() and s.family.strip() and s.name.strip(),'Supply names, target and work')
    raw=s.text.encode()
    check(len(raw)<=500000 and b'\x00' not in raw,'Use UTF-8 below 500 KB')
    parts=[]
    def append(a,b,text=None):
        item={'start':a,'end':b}
        if text is not None: item['dialogue']=text
        body=text if text is not None else raw[a:b].decode()
        if not body.strip(): return
        check(len(body.encode())<=32000,'Split long scenes at a blank line or into shorter files')
        item['event']=digest([s.voice.strip().casefold(), ' '.join(body.split())])
        parts.append(item)
    try:
        if s.format=='discord':
            msgs=json.loads(s.text)['messages']
            byid={}
            for m in msgs:
                author=m['author']['name']
                check(author.strip() and isinstance(m['content'],str),'Unmapped speaker')
                mid=str(m['id'])
                check(mid not in byid,'Duplicate message ID')
                if author==s.voice and m['content'].strip():
                    ref=(m.get('reference') or {}).get('messageId')
                    check(ref is None or str(ref) in byid,'Missing reply parent')
                    ctx=(byid[str(ref)]+'\n') if ref is not None else ''
                    append(0,len(raw),ctx+author+': '+m['content'])
                byid[mid]=author+': '+m['content']
        elif s.format=='jsonl':
            pos=0
            for line in raw.splitlines(True):
                if line.strip():
                    m=json.loads(line)
                    check(m['speaker'].strip() and m['text'].strip(),'Missing speaker or text')
                    if m['speaker']==s.voice: append(pos,pos+len(line),m['speaker']+': '+m['text'])
                pos+=len(line)
        else:
            for block in re.finditer(rb'(?s).+?(?=\r?\n[ \t]*\r?\n|\Z)',raw):
                a,b=block.span()
                if s.format=='rp':
                    speakers=[]
                    for line in raw[a:b].decode().splitlines():
                        if not line.strip(): continue
                        speaker,sep,body=line.partition(':')
                        check(sep and speaker.strip() and body.strip(),'RP: use Speaker: text per line')
                        speakers.append(speaker.strip())
                    if s.voice not in speakers: continue
                append(a,b)
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        raise Invalid('Malformed input or missing speaker; check format')
    check(0<len(parts)<=250,'Need 1–250 target passages')
    return raw,parts

def ingest(repo,s,preview=False,remote=None):
    raw,parts=parse(s)
    fam=s.family.strip().casefold()
    sources=repo.all('source')
    check(not any(x['family']==fam and x['split']!=s.split for x in sources),'Work already assigned to another split')
    known={u['event'] for u in repo.all('unit') if not u.get('withdrawn')}
    unique=[]
    for u in parts:
        if u['event'] not in known:
            unique.append(u)
            known.add(u['event'])
    plan=dict(count=len(unique),duplicates=len(parts)-len(unique),sample=[u.get('dialogue') or raw[u['start']:u['end']].decode() for u in unique[:3]])
    if preview or not unique:return plan
    x=s.model_dump(exclude={'text'})
    x.update(family=fam,remote=remote,sha256=hashlib.sha256(raw).hexdigest(),withdrawn=False)
    repo.put('source',x)
    repo.db.execute('insert into originals values(?,?)',(x['id'],raw))
    for u in unique:
        repo.put('unit',dict(**u,source=x['id'],voice=s.voice,split=s.split,withdrawn=False))
    return dict(**plan,source=x['id'])

def demo():
    return Source(name='Night Shift',voice='Mira',family='Night Shift',format='rp',export=True,synthetic=True,
      text="""Ren: Rough day.
Mira: Want me to sit here with you?

Ren: Please give me steps to repair the lens.
Mira: First cap it, then check the threads.

Mira: My toast is a study in charcoal.

Mira: I am not sure which star we saw.""")
