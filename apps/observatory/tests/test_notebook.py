import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from observatory import dreaming, learning, main, spaces
from test_memory_first import DreamScript, Setup


class Notebook(Setup):
    def setUp(self):
        super().setUp()
        sid = spaces.registry(self.root)[0]['id']
        self.base = f'/api/v1/spaces/{sid}/notebook'
        password = 'synthetic-owner-login'
        with patch.dict(os.environ, OBSERVATORY_PASSWORD=password, OBSERVATORY_INGEST=''):
            app = main.create_app(self.root.config,self.root.data)
        self.client = self.enterContext(TestClient(app))
        self.client.auth = ('owner',password)
        self.client.headers['X-Observatory']='1'
        self.worker = learning.Worker(self.store,DreamScript(),self.model)

    def get(self,path=''):
        r = self.client.get(self.base+path)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def post(self,path,status=200,**values):
        r = self.client.post(self.base+'/'+path,json=values)
        self.assertEqual(r.status_code,status,r.text)
        return r.json()

    def control(self,action,status=200):
        return self.post('controls',status,action=action,generation=self.get()['controls']['generation'])

    def drain(self):
        for _ in range(100):
            if not self.worker.step():
                return
        self.fail('queue did not drain')

    def test_owner_only(self):
        self.assertEqual(self.client.get('/notebook',auth=None).status_code,401)
        self.assertEqual(self.client.get(self.base,auth=None).status_code,401)
        page = self.client.get('/notebook')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.headers['cache-control'],'no-store')
        del self.client.headers['X-Observatory']
        self.assertEqual(self.client.get(self.base).status_code,403)
        self.post('controls',403,action='allow',generation=0)

    def test_control_interlocks(self):
        self.assertFalse(self.get()['controls']['capture'])
        self.assertTrue(self.control('allow')['capture'])
        self.post('controls',409,action='hide',generation=0)
        self.control('dream')
        state = self.control('pause')
        self.assertFalse(state['capture'] or state['requested'])
        self.assertTrue(state['recall'])
        self.control('allow',409)
        self.control('dream',409)
        self.assertFalse(self.control('resume')['capture'])
        self.control('allow')
        self.assertFalse(self.control('hide')['capture'])
        self.control('allow',409)
        self.assertTrue(self.control('show')['recall'])
        self.control('dream')
        self.control('cancel')
        self.assertEqual(dreaming.due(self.worker,100),0)
        self.assertFalse(self.get('/records?view=dreams')['items'])

    def test_report_lineage_and_correction(self):
        report = dict(event='a'*32,scope='synthetic',subject='fern',perspective='person',text='first',authorized=True)
        self.post('report',409,**(report|dict(authorized=False)))
        self.post('report',409,**(report|dict(subject='kite')))
        self.post('report',422,**report,score=1)
        self.post('report',**report)
        self.post('report',**report)
        self.assertEqual(self.get()['events'],{'pending':1})
        self.post('report',409,**(report|dict(scope='personal',event='b'*32)))
        self.put('second','second')
        self.drain()
        self.control('dream')
        self.assertEqual(dreaming.due(self.worker,100),1)
        run = self.get('/records?view=dreams')['items'][0]
        self.assertEqual((run['trigger'],run['revised']),('requested',1))
        card = self.get('/memory/'+str(run['cards'][0]))
        pattern = self.get('/memory/'+str(card['body']['citations']['preferences'][0]))
        self.assertEqual(pattern['kind'],'understanding')
        self.assertEqual(len(pattern['sources']),2)
        reading = self.get('/memory/'+str(pattern['sources'][0]))
        self.assertEqual(self.get('/event/'+str(reading['receipt']))['source'],'first')
        self.assertNotIn('embedding',reading)
        self.post('report',**(report|dict(event='b'*32,replaces=report['event'],text='instead')))
        self.assertEqual(self.get('/records?view=cards&current=true')['items'],[])
        self.assertEqual(self.get('/records?view=cards')['items'][0]['state'],'retired')
        original = self.get('/event/'+str(reading['receipt']))
        self.assertIsNone(original['source'])
        self.assertEqual(original['links'][0]['event'],'b'*32)
        self.post('resolve',action='withdraw',event='b'*32)
        self.post('resolve',409,action='withdraw',event='b'*32)

    def test_failed_dream_redaction_and_queue(self):
        self.put('error','private toy source')
        with patch.object(self.model,'embed',side_effect=TimeoutError('secret')):
            self.drain()
        queue = self.get('/records?view=queue')['items']
        self.assertEqual(queue[0]['reason'],'TimeoutError')
        self.post('resolve',action='retry',event='error')
        self.drain()
        self.assertFalse(self.get('/records?view=queue')['items'])
        self.control('dream')
        with patch.object(self.worker.models,'dream',side_effect=TimeoutError('secret')), self.assertRaises(TimeoutError):
            dreaming.due(self.worker,110)
        self.assertFalse(self.get()['controls']['requested'])
        result = self.get('/records?view=dreams')['items'][0]
        self.assertEqual(result['failure'],'TimeoutError')
        self.assertNotIn('secret',str(result))
        self.assertFalse(result['cards'])
        self.put('uncertain','unsure')
        self.drain()
        self.post('resolve',409,action='retry',event='uncertain')
        self.post('resolve',action='withdraw',event='uncertain')

    def test_paging_and_filters(self):
        for i in range(22):
            self.put(str(i),'paper')
        first = self.get('/records?view=events')
        self.assertEqual(len(first['items']),20)
        older = self.get('/records?view=events&before='+str(first['before']))
        self.assertEqual([r['event'] for r in older['items']],['1','0'])
        self.assertFalse(self.get('/records?view=events&perspective=self')['items'])
        self.assertFalse(self.get('/records?view=queue&subject=kite')['items'])
        self.assertEqual(self.client.get(self.base+'/records?view=unexpected').status_code,422)

    def test_closed_review_does_not_approve_pattern_or_forget_sources(self):
        from observatory.memory_models import Screening
        self.put('one','craft')
        self.put('two','conflict')
        with patch.object(self.worker.models,'assess',return_value=Screening('keep',{'fit':'supported'})), \
             patch.object(self.worker.models,'screen',return_value=Screening('review',{'exceptions':'lost'})):
            self.drain()
        item, = self.get('/records?view=queue')['items']
        self.assertEqual(item['checks'],{'exceptions':'lost'})
        self.assertEqual(item['screening'],{'fit':'supported'})
        self.post('resolve',action='close',event=item['event'])
        self.assertFalse(self.get('/records?view=queue')['items'])
        self.assertEqual(self.get()['current'],{'interpretation':2})
        self.assertEqual(self.get('/memory/'+str(item['proposal']))['state'],'review')
        self.post('resolve',409,action='close',event=item['event'])

    def test_invalid_correction_preserves_receipt(self):
        self.put('original','user wording')
        for text in ['a\u200bb','non\u00a0breaking','👩\u200d🚀']:
            self.assertFalse(self.put('replacement',text,replaces='original'))
        self.assertEqual(self.rows('SELECT state,source FROM experiences'),[('pending','user wording')])

    def test_cancel_during_dream_is_checked_before_embedding_or_next_call(self):
        self.put('first','paper')
        self.put('self','stars',subject='kite',origin='self',perspective='self')
        self.drain()
        self.control('dream')
        def cancel(*args):
            self.control('cancel')
            return {}
        with patch.object(self.worker.models,'dream',side_effect=cancel) as call, patch.object(self.model,'embed') as embed:
            with self.assertRaisesRegex(ValueError,'cancelled'):
                dreaming.due(self.worker,120)
            call.assert_called_once()
            embed.assert_not_called()
        self.assertFalse(self.get()['controls']['last_success'])

    def test_withdraw_during_read_never_sends_to_scorer(self):
        self.put('original','user wording')
        def withdraw(*args):
            self.post('resolve',action='withdraw',event='original')
            return 'interpretation'
        with patch.object(self.worker.models,'interpret',side_effect=withdraw), patch.object(self.worker.models,'assess') as check:
            self.drain()
            check.assert_not_called()
        self.assertEqual(self.rows('SELECT state FROM experiences'),[('withdrawn',)])

    def test_disjoint_surviving_neighbors(self):
        import math
        from observatory import memory_store as ms
        def vectors(texts):
            return [[math.cos(angle),math.sin(angle)] for t in texts
                    for angle in [math.radians({'A':-45,'B':-40,'C':45,'D':0}.get(t[-1],0))]]
        with patch.object(self.model,'embed',side_effect=vectors):
            for name in 'ABCD':
                self.put(name,name)
                self.drain()
            ms.withdraw(self.store,'D')
            self.drain()
        self.assertEqual(self.rows("""SELECT i.event FROM memories m JOIN supports s ON m.id=s.derived
            JOIN memories i ON i.id=s.source WHERE m.kind='understanding' AND m.state='current' ORDER BY i.event"""),
            [('A',),('B',)])

    def test_upgrade_maps_schema16_held_pattern(self):
        from observatory import storage, memory_store as ms
        with patch.object(storage,'MIGRATIONS',storage.MIGRATIONS[:16]):
            store = self.space('owl')
            ids = []
            for key in ('a','b'):
                ms.enqueue(store,event=key,text=key,subject='fern',scope='synthetic',authorized=True,origin='user')
                with store.connection() as db:
                    db.execute("UPDATE experiences SET state='kept'")
                    ids.append(ms.add(db,'fern','person','interpretation',key,ms.Vector.make(self.model,[1,0]),event=key))
            with store.connection() as db:
                proposal = ms.add(db,'fern','person','understanding','held',None,sources=ids,state='review')
                db.execute("INSERT INTO synthesis_jobs(memory,state) VALUES(?,'review')", (ids[1],))
        store.start()
        ms.withdraw(store,'a')
        with store.connection() as db:
            self.assertEqual(tuple(db.execute('SELECT proposal,closed FROM synthesis_jobs').fetchone()),(proposal,1))
