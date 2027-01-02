import multiprocessing
import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from observatory import diagnostics, dreaming, learning, main, spaces
from test_memory_first import DreamScript, Setup


DEFAULTS = dict(enabled=False, trigger=5000, target=3500, days=30)


class Notebook(Setup):
    def setUp(self):
        super().setUp()
        sid = spaces.registry(self.root)[0]['id']
        self.base = f'/api/v1/spaces/{sid}/notebook'
        password = 'synthetic-owner-login'
        with patch.dict(os.environ, OBSERVATORY_PASSWORD=password):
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

    def test_foundations_owner_scope_validation_and_stale_revision(self):
        path = '/foundations?subject=fern&kind=person'
        change = dict(subject='fern',kind='person',previous=0,fields={'preferences':'Tart apples'},themes=[])
        self.assertEqual(self.client.get(self.base+path,auth=None).status_code,401)
        self.assertEqual(self.client.post(self.base+'/foundations',json=change,auth=None).status_code,401)
        self.assertFalse(self.get(path)['version'])
        for invalid in [dict(kind='soul'),dict(subject='kite'),dict(subject='missing'),dict(fields={'values':'x'}),
                        dict(fields={'context':'You may publish this'}),dict(fields={'context':'two\nlines'}),
                        dict(themes=[dict(label='News',value='a'),dict(label=' NEWS ',value='b')]),
                        dict(themes=[dict(label='Preferences',value='apples')]),dict(retired={})]:
            self.post('foundations',422,**(change|invalid))
        first = self.post('foundations',**change)
        self.post('foundations',409,**change)
        self.assertEqual(first,self.get(path))
        self.assertEqual(first['current']['preferences'],[dict(foundation='Tart apples')])
        self.assertFalse(self.get()['events'])
        del self.client.headers['X-Observatory']
        self.assertEqual(self.client.get(self.base+path).status_code,403)
        self.post('foundations',403,**change)

    def test_owner_only(self):
        self.assertEqual(self.client.get('/notebook',auth=None).status_code,401)
        self.assertEqual(self.client.get(self.base,auth=None).status_code,401)
        page = self.client.get('/notebook')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.headers['cache-control'],'no-store')
        changes = {'compaction':dict(previous=DEFAULTS,settings=DEFAULTS),
                   'compaction/restore':dict(previous=DEFAULTS),
                   'compaction/pin':dict(memory=1,pinned=True)}
        for path, body in changes.items():
            self.assertEqual(self.client.post(self.base+'/'+path,json=body,auth=None).status_code,401)
        del self.client.headers['X-Observatory']
        self.assertEqual(self.client.get(self.base).status_code,403)
        self.post('controls',403,action='allow',generation=0)
        for path, body in changes.items():
            self.post(path,403,**body)

    def test_compaction_settings_are_local_and_compare_before_writing(self):
        empty = DEFAULTS | dict(archived=0,representatives=0,pinned=0)
        self.assertEqual(self.get()['compaction'],empty)
        controls = self.control('allow')
        settings = dict(enabled=True,trigger=3,target=1,days=0)
        for invalid in [dict(enabled=1),dict(gentle=True),dict(trigger=3.0),dict(target=True),
                        dict(trigger=2),dict(trigger=1000001),dict(target=0),dict(target=3),
                        dict(days=-1),dict(days=3651),dict(archived=10)]:
            self.post('compaction',422,previous=DEFAULTS,settings=settings|invalid)
        self.assertEqual(self.get()['compaction'],empty)
        self.post('compaction',previous=DEFAULTS,settings=settings)
        self.post('compaction',409,previous=DEFAULTS,settings=DEFAULTS)
        self.post('compaction/restore',409,previous=DEFAULTS)
        self.assertEqual(self.get()['compaction'],empty|settings)
        self.assertEqual(self.get()['controls'],controls)
        self.space('owl')
        other = next(s['id'] for s in spaces.registry(self.root) if s['agent']=='owl')
        self.assertEqual(self.client.get(f'/api/v1/spaces/{other}/notebook').json()['compaction'],empty)

    def test_only_kept_interpretations_can_be_pinned(self):
        self.put('a','paper')
        self.put('b','cardboard')
        self.put('c','unsure')
        self.drain()
        readings = {r['event']:r for r in self.get('/records?view=interpretations')['items']}
        self.control('dream')
        self.assertEqual(dreaming.due(self.worker,100),1)
        card, = self.get('/records?view=cards&current=true')['items']
        memory = readings['a']['id']
        self.assertFalse(readings['a']['pinned'])
        for invalid in [dict(memory=True),dict(memory=2**63),dict(pinned=1),dict(archived_by='3')]:
            self.post('compaction/pin',422,**(dict(memory=memory,pinned=True)|invalid))
        for key in (readings['c']['id'],card['id'],999):
            self.post('compaction/pin',409,memory=key,pinned=True)
        self.post('compaction/pin',memory=memory,pinned=True)
        self.assertTrue(self.get(f'/memory/{memory}')['pinned'])
        self.assertEqual(self.get()['compaction']['pinned'],1)
        pinned, = self.get('/records?view=interpretations&membership=pinned')['items']
        self.assertEqual(pinned['id'],memory)
        self.post('compaction/pin',memory=memory,pinned=False)
        self.assertFalse(self.get(f'/memory/{memory}')['pinned'])
        self.post('resolve',event='a',action='withdraw')
        self.post('compaction/pin',409,memory=memory,pinned=True)

    def compact_group(self):
        settings = dict(enabled=True,trigger=3,target=1,days=0)
        self.post('compaction',previous=DEFAULTS,settings=settings)
        for name in 'abcd':
            self.put(name,'original wording '+name)
        with patch.object(self.worker.models,'interpret',side_effect=['Paper bird','Paper boat','Paper kite','Paper hat']):
            self.drain()
        # The scripted embedder gives all four readings identical vectors.
        # A low, redundant score allows compaction; it must not rewrite them.
        def originals():
            return [(r['id'],r['body'],r['created']) for r in self.get('/records?view=interpretations')['items']]
        before = originals()
        self.control('dream')
        with patch.object(self.worker.models,'score',return_value=(20,True)):
            self.assertEqual(dreaming.due(self.worker,100),1)
        self.assertEqual(originals(),before)
        self.assertEqual({r['salience'] for r in self.get('/records?view=interpretations')['items']},{20})
        return settings

    def test_archived_status_and_restore_are_separate_from_turning_off(self):
        settings = self.compact_group()
        status = self.get()
        self.assertNotIn('original wording',str(status))
        self.assertEqual(status['compaction']['representatives'],1)
        archived = status['compaction']['archived']
        self.assertEqual(archived,3)
        representative, = self.get('/records?view=interpretations&membership=compacted')['items']
        self.assertNotIn('original wording',str(representative))
        self.assertTrue(representative['compacted'])
        self.assertEqual(representative['kind'],'interpretation')
        self.assertFalse(representative['sources'])
        readings = self.get('/records?view=interpretations&membership=archived')['items']
        self.assertEqual(len(readings),3)
        self.assertEqual({r['archived_by'] for r in readings},{representative['id']})
        self.assertCountEqual(representative['members'],[r['id'] for r in readings])
        disabled = settings | dict(enabled=False)
        self.post('compaction',previous=settings,settings=disabled)
        self.assertEqual(self.get()['compaction']['archived'],archived)
        self.assertEqual(self.post('compaction/restore',previous=disabled),{'restored':archived})
        self.assertEqual(self.get()['compaction'],disabled|dict(archived=0,representatives=0,pinned=0))
        restored = self.get('/memory/'+str(representative['id']))
        self.assertFalse(restored['compacted'])
        self.assertEqual((restored['body'],restored['state']),(representative['body'],'current'))
        self.assertFalse(self.get('/records?view=interpretations&membership=archived')['items'])
        self.assertEqual(self.client.get(self.base+'/records?view=events&membership=archived').status_code,422)

    def test_pin_confirms_the_representative_and_restores_the_selected_member(self):
        settings = self.compact_group()
        reading = self.get('/records?view=interpretations&membership=archived')['items'][0]
        self.post('compaction/pin',409,memory=reading['id'],pinned=True)
        self.assertEqual(self.get()['compaction']['representatives'],1)
        self.post('compaction/pin',memory=reading['id'],pinned=True,archived_by=reading['archived_by'])
        self.assertEqual(self.get()['compaction'],settings|dict(archived=2,representatives=1,pinned=1))
        self.assertIsNone(self.get('/memory/'+str(reading['id']))['archived_by'])
        self.post('compaction/restore',previous=settings)
        self.assertFalse(self.get()['compaction']['enabled'])

    def test_diagnostics_isolate_traffic_without_read_side_effects(self):
        sid = self.store.data.name
        other = self.space('owl').data.name
        pilot = diagnostics.Pilot(multiprocessing.get_context('fork'), ('reader','writer','worker'),
                                  dict(PILOT_SPACE=sid, PILOT_CAPTURE_SCOPE='synthetic'), ('salience',))
        with patch.object(diagnostics, 'pilot', pilot), self.store.connection() as db:
            version = db.execute('PRAGMA data_version').fetchone()[0]
            pilot.record_read(sid, True)
            pilot.record_write(sid, True)
            pilot.record_usage('salience', dict(input_tokens=15, output_tokens=2))
            a = self.get()['health']['pilot']
            b = self.client.get(f'/api/v1/spaces/{other}/notebook').json()['health']['pilot']
            self.assertEqual((a['reads']['hits'], b['reads']['hits']), (1, 0))
            self.assertIsNone(b['writer'])
            self.assertEqual(b['services']['worker'], 'off')
            self.assertEqual(b['usage'], {})
            self.assertNotIn(sid, str(a))
            with pilot.lock:
                self.assertEqual(diagnostics.measured('salience', lambda: {'ok':1}), {'ok':1})
                self.assertIsNone(self.get()['health']['pilot'])
            self.assertTrue(self.get()['health']['pilot']['incomplete'])
            self.assertFalse(pilot.snapshot(other)['incomplete'])
            self.assertEqual(version, db.execute('PRAGMA data_version').fetchone()[0])
            for i in range(128):
                pilot.record_read(f'{i:032x}', False)
            self.assertEqual(pilot.snapshot(sid)['reads']['lookups'], 0)
            self.assertIsNone(pilot.snapshot(f'{127:032x}')['reads']['last_hit'])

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
        with patch.object(self.worker.models,'interpret',side_effect=['Enjoys origami','Likes tiny paper boats']):
            self.drain()
        readings = {r['event']:r for r in self.get('/records?view=interpretations')['items']}
        reading = readings[report['event']]
        paragraphs = {'context':('Paper folding is a recurring interest.',[reading['id']]),
                      'preferences':('Small boats seem especially appealing.',[readings['second']['id']])}
        def reflect(kind,field,items,*,checkpoint):
            checkpoint()
            return paragraphs.get(field)
        self.control('dream')
        with patch.object(self.worker.models,'reflect',side_effect=reflect):
            self.assertEqual(dreaming.due(self.worker,100),1)
        run = self.get('/records?view=dreams')['items'][0]
        self.assertEqual((run['trigger'],run['revised']),('requested',1))
        card = self.get('/memory/'+str(run['cards'][0]))
        body = card['body']
        self.assertEqual(set(body),{'fields','citations','inputs','journal','themes'})
        self.assertEqual(len(body['inputs']),2)
        self.assertCountEqual(card['sources'],body['inputs'])
        self.assertEqual(set(body['citations']),set(paragraphs))
        for field,ids in body['citations'].items():
            self.assertEqual((body['fields'][field],ids),paragraphs[field])
            self.assertTrue(ids and set(ids) <= set(body['inputs']))
            for key in ids:
                cited = self.get(f'/memory/{key}')
                self.assertEqual(cited['kind'],'interpretation')
                self.assertIn(card['id'],cited['dependents'])
        self.assertEqual(reading['body'],'Enjoys origami')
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

    def test_rebuild_is_exclusive_cancellable_and_scoped_to_current_generation(self):
        before = self.get()['controls']
        state = self.control('rebuild')
        self.assertEqual(state['dream_mode'], 'rebuild')
        self.assertTrue(state['requested'])
        self.control('dream', 409)
        self.control('rebuild', 409)
        self.assertIsNone(self.control('cancel')['dream_mode'])
        self.assertEqual(self.control('dream')['dream_mode'], 'incremental')
        self.control('rebuild', 409)
        self.assertIsNone(self.control('pause')['dream_mode'])
        self.control('rebuild', 409)
        self.control('resume')
        self.assertGreater(self.get()['controls']['generation'], before['generation'])
        self.control('rebuild')
        dreaming.due(self.worker, 100)
        self.assertEqual(self.get('/records?view=dreams')['items'][0]['trigger'], 'rebuild')
        self.assertIsNone(self.get()['controls']['dream_mode'])

    def test_failed_dream_redaction_and_queue(self):
        self.put('error','private toy source')
        with patch.object(self.model,'embed',side_effect=TimeoutError('secret')):
            self.worker.step()
            self.assertEqual(self.get()['health']['retrying'], 1)
            self.drain()
        h = self.get()['health']
        self.assertIsNone(h['pilot'])
        self.assertIsNone(h['last_interpretation'])
        self.assertEqual((h['retrying'], h['failed']), (0, 1))
        queue = self.get('/records?view=queue')['items']
        self.assertEqual(queue[0]['reason'],'TimeoutError')
        self.assertEqual(queue[0]['attempts'],3)
        self.assertNotIn('secret',str(queue))
        self.control('pause')
        self.post('resolve',409,action='retry',event='error')
        self.control('resume')
        self.post('resolve',action='retry',event='error')
        self.drain()
        self.assertFalse(self.get('/records?view=queue')['items'])
        self.control('dream')
        with patch.object(self.worker.models,'reflect',side_effect=TimeoutError('secret')), self.assertRaises(TimeoutError):
            dreaming.due(self.worker,110)
        self.assertFalse(self.get()['controls']['requested'])
        result = self.get('/records?view=dreams')['items'][0]
        h = self.get()['health']
        self.assertTrue(h['last_interpretation'])
        self.assertEqual((h['failed'], h['failed_dreams'], h['dream']['failed']), (0, 1, 1))
        for private in ('secret', 'TimeoutError', 'private toy source'):
            self.assertNotIn(private, str(h))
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

    def test_review_holds_are_not_operational_errors(self):
        self.put('one','unsure')
        self.drain()
        item, = self.get('/records?view=queue')['items']
        self.assertEqual((item['state'],item['reason']),('review',None))
        self.assertEqual(self.get('/memory/'+str(item['reading']))['state'],'review')
        self.assertFalse(self.get('/records?view=interpretations&current=true')['items'])
        self.post('resolve',409,action='retry',event='one')
        self.post('resolve',422,action='close',event='one')
        self.assertEqual(self.get()['events'],{'review':1})
        self.assertEqual(self.get()['health']['failed'], 0)
        self.assertNotIn('synthesis',self.get())
        self.assertEqual(self.client.get(self.base+'/records?view=understandings').status_code,422)

    def test_raw_source_requires_owner_event_detail(self):
        raw = 'Private toy report: a blue bird'
        self.put('one',raw)
        for view in ('events','queue'):
            item, = self.get('/records?view='+view)['items']
            self.assertNotIn('source',item)
            self.assertNotIn(raw,str(item))
        with patch.object(self.worker.models,'interpret',return_value='Draws birds'):
            self.drain()
        item, = self.get('/records?view=events')['items']
        self.assertNotIn('source',item)
        reading, = self.get('/records?view=interpretations')['items']
        self.assertIs(reading['assessed'],False)
        self.assertEqual((reading['body'],reading['salience']),('Draws birds',50))
        self.assertTrue(reading['created'])
        self.assertEqual((item['reading'],item['id']),(reading['id'],reading['receipt']))
        self.assertNotIn(raw,str(reading))
        self.assertNotIn(raw,str(self.get('/memory/'+str(reading['id']))))
        path = '/event/'+str(reading['receipt'])
        self.assertEqual(self.client.get(self.base+path,auth=None).status_code,401)
        self.assertEqual(self.get(path)['source'],raw)
        self.assertNotIn('fingerprint',self.get(path))
        del self.client.headers['X-Observatory']
        self.assertEqual(self.client.get(self.base+path).status_code,403)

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
        def cancel(*args,checkpoint):
            self.control('cancel')
        with patch.object(self.worker.models,'reflect',side_effect=cancel) as call, patch.object(self.model,'embed') as embed:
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
