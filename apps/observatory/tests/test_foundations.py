"""Dream #0: real notebook transactions, invented wording, no provider access."""
import json
import os
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from observatory import (dreaming, foundations, identities, incremental, learning, linked,
                         llama, memory_store, memory_worker, recall, spaces, verify)
from observatory.fields import THEMES
from test_memory_first import DreamScript, Setup, Script


class Foundations(Setup):
    def save(self, subject='fern', kind='person', fields=None, themes=None, previous=0):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            foundations.save(db, foundations.Edit(subject=subject,kind=kind,previous=previous,
                             fields=fields or {},themes=themes or []))
            return foundations.describe(db, subject, kind)

    def read(self, subject='fern', kind='person'):
        with self.store.connection() as db:
            return foundations.describe(db, subject, kind)

    def test_first_turn_three_cards_no_evidence_no_third_party(self):
        sid = spaces.registry(self.root)[0]['id']
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='jay',label='Jay',previous=0))
        accounts = {}
        for name in ('kite','fern','jay'):
            account = dict(harness='openclaw',instance='dry',kind='agent' if name=='kite' else 'human',external_id=name)
            identities.link(self.root,sid,identities.Link(subject=name,account=account))
            accounts[name] = account
        reader = linked.LinkedReader(self.root,'dry','a'*64,unified=True)
        def query(who):
            return reader.project(dict(observer=accounts['kite'],sender=accounts[who],cue='Finch and maps?'))
        self.assertIsNone(query('fern')['cards'])
        for subject,kind,field in [('kite','soul','values'),('fern','person','context'),('fern','relationship','nature')]:
            self.save(subject,kind,{field:'Seed '+kind},[dict(label='Maps',value='Paper '+kind)])
        answer = query('fern')
        self.assertFalse(answer['memories'])
        for kind,card in answer['cards'].items():
            self.assertEqual(len(card),2)
            self.assertEqual(card['theme_01'],[{'foundation':'Maps: Paper '+kind}])
        other = query('jay')
        self.assertFalse(other['mentions'])
        self.assertEqual(other['cards'],dict(soul=answer['cards']['soul'],person={},relationship={}))
        with self.space('owl').connection() as db:
            self.assertIsNone(recall.snapshot(db,SimpleNamespace(observer='owl',subject='fern')))
        for table in ('memories','experiences','memory_vectors','supports','dream_runs','recall_terms'):
            self.assertFalse(self.rows('SELECT 1 FROM '+table))
        with self.store.connection() as db:
            db.execute('UPDATE notebook SET recall=0')
        self.assertIsNone(query('fern')['cards'])
        verify.verify(self.root)

    def test_hybrid_incremental_rebuild_correction_and_withdrawal(self):
        self.enterContext(patch.dict(os.environ,clear=True,LLAMA_ORIGIN='http://localhost'))
        start = self.save(fields={'preferences':'Seed fruit','context':'Seed coast'},
                          themes=[dict(label='Local   Art',value='Seed canvas'),dict(label='Books',value='Seed verse')])
        self.assertEqual(len(start['current']),4)
        self.assertTrue(self.put('a','They prefer pears and draw birds.'))
        self.assertFalse(self.read()['current'])
        intake = learning.Worker(self.store,Script(),self.model)
        intake.step()
        self.assertFalse(self.read()['current'])
        profile = llama.Profile(url='http://localhost',model='local',context=16384)
        model = memory_worker.models(profile,'llama/local',policy=incremental.Policy('route',3,80),hybrid=True)
        worker = learning.Worker(self.store,model,self.model,dream_interval=1)
        def answer(role,prompt,data,schema):
            self.assertNotIn('Seed',str(data))
            keys = schema['properties']
            if 'salience' in keys:
                return '{"salience":40,"redundant":false}'
            if 'passages' in keys:
                return json.dumps(dict(passages=[dict(value='They draw birds.',citations=[1])] if active else None))
            if 'questions' in data:
                fields = dict.fromkeys(keys)
                if active:
                    fields['preferences'] = dict(value='Pears',citations=[1])
                return json.dumps(fields)
            if 'verdict' in keys:
                return '{"verdict":"supported"}'
            if 'groups' in keys:
                return '{"groups":[{"title":"local art","members":[1]}]}'
            if 'selected' in keys:
                return '{"selected":[1]}'
            raise AssertionError(keys)
        model.generate = answer
        active = True
        self.assertEqual(dreaming.due(worker,1),1)
        evolved = self.read()
        self.assertEqual(evolved['retired'],{'preferences':'developed'})
        self.assertEqual(evolved['current']['preferences'],[dict(tentative='Pears')])
        self.assertEqual(evolved['current']['theme_02'],[dict(foundation='Books: Seed verse')])
        self.assertNotIn('Seed',str(self.rows('SELECT body FROM memories')))
        self.assertEqual(dreaming.due(worker,2),0)
        self.assertFalse(model.full)
        self.assertEqual(dreaming.consolidate(worker),0)
        self.assertEqual(self.read()['version'],evolved['version'])
        active = False
        self.assertTrue(self.put('b','Now they study tides.',replaces='a'))
        self.assertFalse(self.read()['current'])
        intake.step()
        self.assertEqual(dreaming.consolidate(worker),1)
        expected = {'context':[dict(foundation='Seed coast')], 'theme_01':[dict(foundation='Local   Art: Seed canvas')], 'theme_02':[dict(foundation='Books: Seed verse')]}
        self.assertEqual(self.read()['current'],expected)
        memory_store.withdraw(self.store,'b')
        self.assertEqual(self.read()['current'],expected)
        verify.verify(self.root)

    def test_failed_publication_cannot_consume_a_seed(self):
        initial = self.save(fields={'preferences':'Dry fruit'})
        worker = learning.Worker(self.store,DreamScript(),self.model)
        self.assertTrue(self.put('fruit','Pears'))
        worker.step()
        with patch('observatory.dreaming.compaction.compact',side_effect=ValueError('stop')):
            with self.assertRaisesRegex(ValueError,'stop'):
                dreaming.consolidate(worker)
        self.assertEqual(self.read()['version'],initial['version'])
        self.assertFalse(self.rows("SELECT 1 FROM memories WHERE kind='card'"))
        self.assertEqual(dreaming.consolidate(worker),1)
        self.assertEqual(self.read()['retired'],{'preferences':'developed'})
        memory_store.withdraw(self.store,'fruit')
        self.assertFalse(self.read()['current'])

    def test_full_theme_capacity_order_and_history(self):
        state = dict(fields={},retired={},themes=[dict(label='Topic '+str(i),value='Text') for i in range(15)])
        self.assertFalse(foundations._displace(state,{'theme_01':'Reflection: TOPIC 2: New', 'theme_02':'Sport: Skiing'}))
        self.assertFalse(foundations._displace(state,{slot:'Other: Entry' for slot in THEMES}))
        self.assertEqual(state['retired'],{})
        with self.store.connection() as db:
            full = {slot:[dict(tentative='Other: Entry')] for slot in THEMES}
            self.assertEqual(foundations._project(db,'fern','person',full,state,0)[0],full)
            restored = foundations._project(db,'fern','person',{},state,0)[0]
            self.assertEqual(len(restored),15)
            self.assertEqual(restored['theme_15'],[dict(foundation='Topic 14: Text')])
        first = self.save(fields={'preferred_name':'Fenn'})
        cleared = self.save(previous=first['version'])
        self.assertFalse(cleared['current'])
        with self.store.connection() as db:
            earlier = foundations.describe(db,'fern','person',cleared['version'])
            self.assertEqual(earlier['fields'],first['fields'])
            self.assertFalse(earlier['current'])
            for sql in ("UPDATE foundation_versions SET body='{}'",'DELETE FROM foundation_versions'):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        verify.verify(self.root)
