from distillery.library import *
import unittest,tempfile

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.store=Store(self.root/'data',self.root/'config')

class Library(Base):
    def test_restore(self):
        with self.store.tx() as r:
            s=demo()
            self.assertEqual(ingest(r,s,True)['count'],4)
            self.assertFalse(r.all('unit'))
            self.assertEqual(ingest(r,s)['count'],4)
        with Store(self.root/'data',self.root/'config').tx() as r:
            self.assertEqual(ingest(r,s)['duplicates'],4)
            self.assertEqual(len(r.all('unit')),4)
            with self.assertRaises(Invalid):ingest(r,s.model_copy(update={'split':'eval'}))
    def test_roundtrip(self):
        s=demo()
        s.text='Mira: hé🌙\r\n\r\nMira: tea'
        with self.store.tx() as r:
            ingest(r,s)
            self.assertEqual(r.text(r.all('unit')[0]),'Mira: hé🌙')
            self.assertEqual(r.db.execute("select bytes from originals").fetchone()[0],s.text.encode())
    def test_speakers(self):
        s=demo()
        s.format='discord'
        s.text=dump({'messages':[{'id':1,'author':{'name':'A'},'content':'hi'},{'id':2,'author':{'name':'Mira'},'reference':{'messageId':1},'content':'hello'}]})
        self.assertEqual(parse(s)[1][0]['dialogue'],'A: hi\nMira: hello')
        s.format='jsonl'
        s.text='{"speaker":"Mira","text":"yes"}'
        self.assertEqual(len(parse(s)[1]),1)
        s.format='rp'
        s.text='unknown'
        with self.assertRaises(Invalid):parse(s)
    def test_personal_source(self):
        item = demo().model_dump(exclude={'cloud', 'export'})
        for bad in (None, 'false', 0):
            with self.assertRaises(ValidationError):
                Source(**dict(item, synthetic=bad))
        with self.store.tx() as r:
            ident = ingest(r, Source(**dict(item, synthetic=False)))['source']
            saved = r.get('source', ident)
            for key in ('synthetic', 'cloud', 'export'):
                self.assertIs(saved[key], False)

from distillery.engine import *
from unittest.mock import patch
def enqueue(r,stage='read',ids=None,force=False,rev=None):
    q=plan(r,stage,ids or [],rev,force)
    return queue(r,q,q['token'])

class Runs(Base):
    def test_10_plus_2(self):
        env=patch.dict(os.environ,ENABLE_OPENAI='yes',OPENAI_API_KEY='mock',INPUT_USD_M='20',OUTPUT_USD_M='80',MAX_USD='25')
        env.start()
        self.addCleanup(env.stop)
        calls=[]
        def mock(req):
            d=json.loads(req.content)
            self.assertFalse(d['store'])
            calls.append(d)
            out=dump(simulate('read',json.loads(d['input'])))
            return httpx.Response(200,json={'status':'completed','model':ASTRA,'output':[{'type':'message','content':[{'type':'output_text','text':out}]}]})
        def drain():
            while step(self.store,httpx.MockTransport(mock)):pass
        with self.store.tx() as r:
            recover(r)
            old=r.settings()['active']['read']
            rev=save_profile(r,Profile(provider='openai',model=ASTRA))['id']
            enqueue(r,'bench',rev=rev)
        drain()
        self.assertEqual(len(calls),1)
        calls.clear()
        with self.store.tx() as r:
            activate(r,rev,['read'])
            s=demo()
            s.cloud=True
            s.text='\n\n'.join('Mira: star '+str(n) for n in range(10))
            ingest(r,s)
            enqueue(r)
        drain()
        self.assertEqual(len(calls),10)
        self.store=Store(self.root/'data',self.root/'config')
        with self.store.tx() as r:
            recover(r)
            activate(r,old,['read'])
            self.assertEqual(plan(r,'read',[])['skipped'],10)
            activate(r,rev,['read'])
            s.text='Mira: rough A\n\nMira: rough B'
            ingest(r,s)
            self.assertEqual(len(plan(r,'read',[])['calls']),2)
            enqueue(r)
        drain()
        self.assertEqual(len(calls),12)
        with self.store.tx() as r:enqueue(r,'read',[r.all('unit')[0]['id']],True)
        drain()
        self.assertEqual(len(calls),13)
    def test_interrupt(self):
        with self.store.tx() as r:
            recover(r)
            ingest(r,demo())
            enqueue(r)
            r.put('job',r.all('job')[0]|{'state':'running'})
            recover(r)
            self.assertTrue(r.settings()['paused'])
            self.assertEqual(r.all('job')[0]['state'],'failed')
    def test_validation(self):
        out=simulate('read',{'a':'toast'})
        with self.assertRaises(Invalid):validate('read',out,{'b':{}})
        with self.assertRaises(Invalid):packets(Profile(context=1024),'read',{})
    def test_llama(self):
        with patch.dict(os.environ,LLAMA_ORIGIN='http://local:8080'):
            def fail(req):return httpx.Response(200,json={'choices':[{'finish_reason':'length'}]})
            with self.assertRaises(Invalid):infer(Profile(provider='llama'),'read',{},httpx.MockTransport(fail))
            def success(req):return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':dump(simulate('read',{'a':'toast'}))}}]})
            self.assertEqual(infer(Profile(provider='llama'),'read',{'a':'toast'},httpx.MockTransport(success))[0]['support'],['a'])
from distillery.workshop import *

class Workshop(Base):
    def test_export_source_splits(self):
        with self.store.tx() as r:
            ingest(r,demo())
            ingest(r,demo().model_copy(update=dict(family='Morning',split='eval',text='Mira: Good morning.')))
            train,*_,held=r.all('unit')
            job=r.put('job',dict(decision='Approved',state='done',rev='mock'))
            example=r.put('example',dict(parent=job['id'],generation=job['id'],decision='Approved',
                units=[train['id'],held['id']],user='Hello?',assistant='Good day.'))
            ids=[example['id']]
            for units in (example['units'],list(reversed(example['units']))):
                r.put('example',example|dict(units=units))
                with self.assertRaisesRegex(Invalid,'Mixed source splits'):bundle(r,ids)
            r.put('example',example|dict(units=[train['id']]))
            for change in (dict(split='eval'),dict(withdrawn=True)):
                r.put('unit',train|change)
                with self.assertRaises(Invalid):bundle(r,ids)
            r.put('unit',train)
            src=r.get('source',train['source'])
            for change in (dict(split='unknown'),dict(sha256=''),dict(synthetic=1),dict(export=False)):
                r.put('source',src|change)
                with self.assertRaises(Invalid):bundle(r,ids)
            self.assertFalse(r.all('bundle'))
            r.put('source',src)
            bundle(r,ids)
            self.assertEqual(len(r.all('bundle')),1)

    def test_export_duplicate_prompt_with_different_answers(self):
        with self.store.tx() as r:
            ingest(r,demo())
            unit=r.all('unit')[0]
            job=r.put('job',dict(decision='Approved',state='done',rev='mock'))
            base=dict(parent=job['id'],generation=job['id'],decision='Approved',units=[unit['id']])
            a=r.put('example',dict(**base,user='What now?',assistant='Take a break.'))
            b=r.put('example',dict(**base,user=' WHAT\n NOW? ',assistant='Turn the dial to the left.'))
            with self.assertRaisesRegex(Invalid,'Repeated prompt'):bundle(r,[a['id'],b['id']])
            self.assertFalse(r.all('bundle'))
            r.put('example',b|dict(user='How do I adjust the radio?'))
            bundle(r,[a['id'],b['id']])  # Sharing a source within the split is allowed.

    def test_withdraw(self):
        with self.store.tx() as r:
            recover(r)
            src=ingest(r,demo())['source']
            enqueue(r)
        while step(self.store):pass
        with self.store.tx() as r:
            ids=[j['id'] for j in r.all('job')][:2]
            enqueue(r,'synthesis',ids)
        step(self.store)
        with self.store.tx() as r:
            i=r.all('job')[-1]['id']
            review(r,Review(kind='job',id=i,decision='Approved',edit='Conditional help'))
            enqueue(r,'draft',[i])
        step(self.store)
        with self.store.tx() as r:
            x=r.all('example')[0]
            ids=[x['id']]
            with self.assertRaises(Invalid): bundle(r,ids)
            review(r,Review(kind='example',id=x['id'],decision='Approved',user=x['user'],assistant=x['assistant']))
            b=bundle(r,ids)
            self.assertEqual(b,bundle(r,ids))
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                self.assertEqual(json.loads(z.read('train.jsonl'))['messages'][1]['content'],x['assistant'])
                self.assertEqual(z.read('eval.jsonl'),b'')
            enqueue(r,'critique',ids)
            withdraw(r,src)
            self.assertFalse(r.all('bundle')[0]['valid'])
            self.assertFalse(r.all('job')[-1].get('items'))
            with self.assertRaises(Invalid):bundle(r,ids)
        self.assertFalse(step(self.store))
    def test_sync(self):
        c=Change(id='a',op='upsert',authorized=True,text='hello')
        page=Feed(instance='mock',synthetic=True,cursor=0,changes=[c])
        with self.store.tx() as r:
            sync(r,page)
            self.assertTrue(sync(r,page)['replayed'])
            page.cursor=1
            c.text='corrected'
            sync(r,page)
            self.assertTrue(r.all('source')[0]['withdrawn'])
        page.cursor=2
        page.changes=[Change(id='a',op='withdraw'),Change(id='b',op='upsert')]
        with self.assertRaises(Invalid):
            with self.store.tx() as r:sync(r,page)
        with self.store.tx() as r:
            self.assertEqual(r.settings()['cursor'],2)
            self.assertFalse(r.all('source')[-1]['withdrawn'])
            page.instance='another'
            with self.assertRaises(Invalid):sync(r,page)
    def test_local_only(self):
        with self.store.tx() as r:
            recover(r)
            ingest(r,demo())
            rev=save_profile(r,Profile(provider='openai',model=ASTRA))['id']
            r.put('profile',r.get('profile',rev)|{'validated':True})
            with self.assertRaisesRegex(Invalid,'Local-only'):plan(r,'read',[],rev)

from distillery.main import web
from fastapi.testclient import TestClient
class API(Base):
    def test_http(self):
        key='test-only-owner-123'
        with patch.dict(os.environ,OWNER_PASSWORD=key,DATA_DIR=str(self.root/'data'),CONFIG_DIR=str(self.root/'config')):
            with TestClient(web()) as c:
                self.assertTrue(c.get('/health/ready').json()['ready'])
                self.assertEqual(c.get('/api/state').status_code,401)
                c.auth=('owner',key)
                self.assertEqual(c.post('/api/sample').status_code,403)
                c.headers.update({'X-Distillery':'1'})
                self.assertEqual(c.post('/api/sample',json={}).json()['count'],4)
                self.assertEqual(c.post('/api/import',json={'text':'NEVER_ECHO'}).status_code,400)
                self.assertEqual(c.post('/api/queue',json={'stage':'read','token':'stale'}).status_code,400)
                self.assertEqual(c.post('/api/plan',json={'stage':'read','force':True}).status_code,400)
                q=c.post('/api/plan',json={'stage':'read'}).json()
                self.assertEqual(c.post('/api/queue',json={'stage':'read','token':q['token']}).status_code,200)
            with TestClient(web()) as c:
                c.auth=('owner',key)
                self.assertEqual(len(c.get('/api/state').json()['job']),4)
from distillery.verify import verify
class Regression(Base):
    def test_cold_backup(self):
        import shutil
        with self.store.tx() as r:
            recover(r)
            ingest(r,demo())
            enqueue(r)
        while step(self.store):pass
        backup=self.root/'backup'
        shutil.copytree(self.root/'data',backup)
        self.assertGreater(verify(backup/'distillery.db'),10)
        with Store(backup,self.root/'restored_config').tx() as r:
            self.assertEqual(plan(r,'read',[])['skipped'],4)
    def test_budget(self):
        with patch.dict(os.environ,ENABLE_OPENAI='yes',OPENAI_API_KEY='mock',INPUT_USD_M='10',OUTPUT_USD_M='100',MAX_USD='0.001'):
            with self.store.tx() as r:
                rev=save_profile(r,Profile(provider='openai',model=ASTRA))['id']
                with self.assertRaisesRegex(Invalid,'ceiling'):plan(r,'bench',[],rev)
    def test_refusal(self):
        def refuse(req):
            return httpx.Response(200,json={'status':'completed','output':[{'type':'message','content':[{'type':'refusal'}]}]})
        with self.assertRaisesRegex(Invalid,'Refusal'):
            infer(Profile(provider='openai',model=ASTRA),'read',{},httpx.MockTransport(refuse))
    def test_failed_request_stays_failed(self):
        with patch.dict(os.environ,LLAMA_ORIGIN='http://mock'):
            with self.store.tx() as r:
                recover(r)
                p=save_profile(r,Profile(provider='llama'))
                enqueue(r,'bench',rev=p['id'])
            def fail(req):raise httpx.ReadTimeout('hidden')
            step(self.store,httpx.MockTransport(fail))
            with self.store.tx() as r:
                self.assertTrue(r.settings()['paused'])
                self.assertFalse(r.get('profile',p['id'])['validated'])
                self.assertNotIn('hidden',r.all('job')[0]['error'])
            self.assertFalse(step(self.store))
    def test_no_finding_is_saved(self):
        s=demo()
        s.text='Mira: ordinary text'
        with self.store.tx() as r:
            recover(r)
            ingest(r,s)
            enqueue(r)
        step(self.store)
        with self.store.tx() as r:
            self.assertEqual(r.all('job')[0]['result']['claim'],'')
            self.assertEqual(plan(r,'read',[])['calls'],[])
    def test_edit_invalidates_derived(self):
        with self.store.tx() as r:
            recover(r)
            ingest(r,demo())
            enqueue(r)
        while step(self.store):pass
        with self.store.tx() as r:
            i=r.all('job')[0]['id']
            review(r,Review(kind='job',id=i,decision='Approved'))
            enqueue(r,'draft',[i])
            review(r,Review(kind='job',id=i,decision='Approved',edit='different'))
            self.assertEqual(r.all('job')[-1]['state'],'stale')
        self.assertFalse(step(self.store))

class Bench(Base):
    def test_two_profiles(self):
        from distillery.bench import summary
        with self.store.tx() as r:
            recover(r)
            for label in ['A','B']:
                p=save_profile(r,Profile(model=label))
                proposal=plan(r,'calibration',[],p['id'])
                for c in proposal['calls']:
                    self.assertNotIn('expected',dump(c['body']))
                    self.assertNotIn('abstain',dump(c['body']))
                queue(r,proposal,proposal['token'])
        while step(self.store):pass
        with self.store.tx() as r:
            groups=summary(r.all('job'))
            self.assertEqual(len(groups),2)
            self.assertEqual([x['agreements'] for x in groups],[7,7])
            self.assertFalse(r.all('source'))
            self.assertEqual(plan(r,'read',[])['calls'],[])
    def test_replay(self):
        with self.store.tx() as r:
            recover(r)
            ingest(r,demo())
            q=plan(r,'read',[])
            queue(r,q,q['token'])
            with self.assertRaises(Invalid):queue(r,plan(r,'read',[]),q['token'])
    def test_distinct_split(self):
        with self.store.tx() as r:
            recover(r)
            s=demo()
            ingest(r,s)
            s.family='Another'
            s.split='eval'
            s.text='Mira: rough weather'
            ingest(r,s)
            enqueue(r)
        while step(self.store):pass
        with self.store.tx() as r:
            with self.assertRaisesRegex(Invalid,'splits'):plan(r,'synthesis',[r.all('job')[0]['id'],r.all('job')[-1]['id']])
