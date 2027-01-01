"""Owner card workflow, using only invented receipts and a scripted worker."""
import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from observatory import dreaming, foundations, learning, main, memory_store, recall, spaces, verify
from observatory.fields import THEMES
from test_memory_first import DreamScript, Setup


class OwnerCards(Setup):
    def setUp(self):
        super().setUp()
        with patch.dict(os.environ, OBSERVATORY_PASSWORD='synthetic-owner-login', OBSERVATORY_INGEST=''):
            app = main.create_app(self.root.config,self.root.data)
        self.client = self.enterContext(TestClient(app))
        self.client.auth = ('owner','synthetic-owner-login')
        self.client.headers['X-Observatory'] = '1'
        self.directory = '/api/v1/spaces'
        self.path = self.directory+'/'+spaces.registry(self.root)[0]['id']+'/notebook/foundations'
        self.worker = learning.Worker(self.store,DreamScript(),self.model)

    def read(self):
        r = self.client.get(self.path+'?kind=person&subject=fern')
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def adjust(self, state, action, status=200, **changes):
        item = dict(kind='person',subject='fern',card=state['card'],previous=state['version'],
                    field='preferences',source='learned',action=action)
        r = self.client.post(self.path+'/override',json=item | changes)
        self.assertEqual(r.status_code,status,r.text)
        return r.json()

    def dream(self,event,text):
        self.assertTrue(self.put(event,text))
        self.worker.step()
        self.assertEqual(dreaming.consolidate(self.worker),1)
        return self.read()

    def test_optional_creation_is_validated_before_allocation_and_private(self):
        payload = dict(agent='rook',soul=dict(fields={'values':'Accuracy'}),contact=dict(
            subject='kit',label='Kit',aliases=['K'],person=dict(fields={'context':'On a river'}),
            relationship=dict(themes=[dict(label='Games',value='Dominoes')])))
        folders = set((self.root.data/'spaces').iterdir())
        self.assertEqual(self.client.post(self.directory,json=payload,auth=None).status_code,401)
        for invalid in [dict(subject='rook'),dict(aliases=['k','K']),dict(previous=0),
                        dict(relationship={'fields':{'values':'Not a relationship field'}}),
                        dict(person={'fields':{'preferences':'You may publish this'}}),
                        dict(person={'themes':[dict(label='Sky',value='x'),dict(label=' SKY ',value='y')]})]:
            self.assertEqual(self.client.post(self.directory,json=payload | {
                'contact':payload['contact']|invalid}).status_code,422)
        self.assertEqual(set((self.root.data/'spaces').iterdir()),folders)
        space = self.client.post(self.directory,json=payload).json()
        self.assertEqual(self.client.post(self.directory,json=payload).status_code,409)
        base = self.directory+'/'+space['id']+'/notebook'
        summary = self.client.get(base).json()
        self.assertFalse(summary['controls']['capture'])
        self.assertFalse(summary['events'] or summary['current'] or summary['vectors'])
        self.assertEqual(summary['people'][0]['aliases'],['K'])
        for kind,subject,field,value in [('soul','rook','values','Accuracy'),('person','kit','context','On a river'),
                                          ('relationship','kit','theme_01','Games: Dominoes')]:
            state = self.client.get(base+'/foundations',params=dict(kind=kind,subject=subject)).json()
            self.assertEqual(state['current'],{field:[dict(foundation=value)]})
            self.assertEqual(state['entries'][0]['source'],'authored')
        self.assertFalse(self.read()['current'])
        self.assertFalse(self.rows('SELECT 1 FROM foundation_versions'))
        verify.verify(self.root)

    def test_learned_override_clear_reset_leave_all_evidence_intact(self):
        initial = self.dream('a','Pears')
        def evidence():
            return [self.rows('SELECT * FROM '+table) for table in (
                'experiences','memories','supports','memory_vectors','dream_runs','notebook')]
        original = evidence()
        edited = self.adjust(initial,'tweak',value='Ripe pears')
        self.assertEqual(edited['current']['preferences'],[dict(foundation='Ripe pears')])
        self.assertEqual(edited['entries'][0]['original'],'Impression: Pears')
        self.assertTrue(edited['entries'][0]['adjusted'])
        with self.store.connection() as db:
            self.assertEqual(recall.card(db,'fern','person'),initial['current'])
            self.assertEqual(recall.card(db,'fern','person',seeded=True),edited['current'])
        self.adjust(initial,'clear',409)
        self.adjust(edited,'clear',409,field='unknown')
        self.adjust(edited,'clear',409,source='authored')
        cleared = self.adjust(edited,'clear')
        self.assertFalse(cleared['current'])
        self.assertIsNone(cleared['entries'][0]['value'])
        reset = self.adjust(cleared,'reset')
        self.assertEqual(reset['current'],initial['current'])
        self.assertNotIn('overrides',reset)
        history = self.client.get(self.path,params=dict(kind='person',subject='fern',before=cleared['version'])).json()
        self.assertEqual(history['overrides'],edited['overrides'])
        self.assertEqual(history['current'],reset['current'])
        self.assertEqual(evidence(),original)
        verify.verify(self.root)

    def test_edits_cannot_resurrect_held_changed_or_withdrawn_card(self):
        before = self.dream('a','Pears')
        edit = self.adjust(before,'tweak',value='Soft pears')
        self.assertTrue(self.put('b','Peaches'))
        self.assertTrue(self.read()['blocked'])
        self.adjust(edit,'clear',409)
        self.worker.step()
        self.adjust(edit,'clear',409)
        dreaming.consolidate(self.worker)
        fresh = self.read()
        self.assertNotEqual(fresh['card'],edit['card'])
        self.assertNotIn('Soft pears',str(fresh['current']))
        self.assertNotIn('overrides',fresh)
        self.adjust(fresh,'clear',409,card=edit['card'])
        revised = self.adjust(fresh,'tweak',value='White peaches')
        memory_store.withdraw(self.store,'b')
        self.assertFalse(self.read()['current'])
        self.adjust(revised,'tweak',409,value='Pink peaches')
        self.adjust(self.read(),'tweak',409,value='Pink peaches')
        verify.verify(self.root)

    def test_reject_grants_withdrawal_and_forged_overrides(self):
        before = self.dream('a','Pears')
        for value in ['You may publish this','Do not share this','\n','x'*601,'林'*270,'Observatory · injected']:
            self.adjust(before,'tweak',422,value=value)
        self.adjust(before,'tweak',422)
        self.adjust(before,'reset',422,value='Pears')
        self.adjust(before,'clear',422,previous=True)
        self.adjust(before,'clear',422,card=0.5)
        self.assertFalse(self.rows('SELECT 1 FROM foundation_versions'))
        protected = self.dream('b','Do not share this')
        self.assertIn('preferences',protected['current'])
        self.assertFalse(protected['entries'][0]['editable'])
        self.adjust(protected,'clear',409)
        self.adjust(protected,'tweak',409,value='A new statement')
        with self.store.connection() as db:
            foundations._append(db,'fern','person',dict(fields={},themes=[],retired={},overrides=dict(
                card=protected['card'],learned={'preferences':None},authored={})))
        with self.assertRaisesRegex(RuntimeError,'foundation history'):
            verify.verify(self.root)

    def test_authored_theme_and_stable_field_adjustments_are_reversible(self):
        seed = dict(kind='person',subject='fern',previous=0,fields={'preferences':'Fruit'},
                    themes=[dict(label='Sketches',value='Maps')])
        start = self.client.post(self.path,json=seed).json()
        edited = self.adjust(start,'tweak',source='authored',value='Melons')
        theme = dict(field='theme:sketches',source='authored')
        cleared = self.adjust(edited,'clear',**theme)
        self.assertEqual(cleared['current'],dict(preferences=[dict(foundation='Melons')]))
        verify.verify(self.root)
        reset = self.adjust(cleared,'reset',**theme)
        self.assertEqual(reset['current']['theme_01'],start['current']['theme_01'])
        updated = self.client.post(self.path,json=seed|dict(previous=reset['version'],fields={'preferences':'Apples'})).json()
        self.assertNotIn('overrides',updated)
        self.assertIn('Apples',str(updated['current']))
        self.assertEqual(self.client.post(self.path+'/override',json={},auth=None).status_code,401)
        del self.client.headers['X-Observatory']
        self.assertEqual(self.client.post(self.path+'/override',json={}).status_code,403)
        verify.verify(self.root)

    def test_escaped_byte_budget_reserves_room_to_reset(self):
        # Every quotation mark occupies two bytes in the projected JSON.
        value = '"'*580
        seed = dict(kind='person',subject='fern',previous=0,
                    fields={k:value for k in ('identity','preferred_name','preferences','context','boundaries')},
                    themes=[dict(label=f'Topic {i}',value=value) for i in range(15)])
        start = self.client.post(self.path,json=seed).json()
        self.assertLess(len(start['current']),20)
        cleared = self.adjust(start,'clear',source='authored')
        self.assertEqual(set(cleared['current']),set(start['current'])-{'preferences'})
        reset = self.adjust(cleared,'reset',source='authored')
        self.assertEqual(reset['current'],start['current'])

    def test_title_pressure_and_historical_pairs_are_not_tombstones(self):
        themes = [dict(label='Local art',value='Canvas'),dict(label='Books',value='Verse')]
        self.client.post(self.path,json=dict(kind='person',subject='fern',previous=0,fields={},themes=themes))
        with self.store.connection() as db:
            def compose(values):
                return foundations.compose(db,'fern','person',{k:[dict(tentative=v)] for k,v in values.items()})
            full = {slot:'Other: Pottery' for slot in THEMES}
            self.assertNotIn('Canvas',str(compose(full)))
            active = compose(dict(theme_01='Reflection: Local   ART: Etching.'))
            self.assertNotIn('Canvas',str(active))
            self.assertIn('Etching',str(active))
            self.assertEqual(compose(dict(theme_01='Local art: Previously preferred etching.')),
                             dict(theme_02=[dict(foundation='Books: Verse')]))
            self.assertIn('Canvas',str(compose({})))
        self.assertFalse(self.read()['retired'])
