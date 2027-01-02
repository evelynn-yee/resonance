"""Synthetic hybrid protocol, not a semantic evaluation."""
import json
from model_fixture import models
from unittest.mock import patch

from observatory import (dreaming, hybrid, learning, llama, memory_store as ms, recall, verify)
from observatory.fields import FOUNDATIONS, THEMES
from test_memory_first import Setup, Script


class Hybrid(Setup):
    def setUp(self):
        super().setUp()
        self.profile = llama.Profile(url='http://localhost',model='local',context=16384)
        self.brain = models(self.profile, 'llama/organizer', 'llama/dreamer', generate=self.send)
        self.calls=[]
        self.items={1:dict(id=1,value='I drew the chart.',created='2026-12-01')}
        self.notes=['I wonder whether the layout mattered.', 'I wonder how to draw the next one.']
        self.select=[2]

    def send(self, role, prompt, data, schema):
        self.calls.append((role.model,prompt,data,schema))
        keys = schema['properties']
        if 'passages' in keys:
            return json.dumps(dict(passages=[dict(value=t,citations=[data['items'][0]['id']])
                                             for t in self.notes] or None))
        if 'verdict' in keys:
            return json.dumps(dict(verdict='reflection' if 'reflection' in keys['verdict']['enum'] else 'supported'))
        if 'groups' in keys:
            return json.dumps(dict(groups=[dict(title='Drawing choices',members=[e['number'] for e in data['entries']])]))
        if 'selected' in keys:
            return json.dumps(dict(selected=self.select))
        if 'questions' in data:
            return json.dumps(dict.fromkeys(keys))
        raise AssertionError(keys)

    def build(self,prior=None,kind='soul'):
        return json.loads(hybrid.build(self.brain,kind,self.items,prior or {},lambda:None))

    def test_order_private_entries_and_roles(self):
        card=self.build()
        self.assertEqual(len(card['journal']),2)
        self.assertEqual(card['themes'],{'theme_01':2})
        self.assertNotIn(self.notes[0],ms.searchable('card',json.dumps(card)))
        self.assertIn(self.notes[1],card['fields']['theme_01'])
        calls=[next(iter(c[3]['properties'])) for c in self.calls]
        self.assertEqual(calls,['passages','verdict','verdict','identity','groups','selected','verdict'])
        self.assertEqual([c[0] for c in self.calls],['dreamer']*4+['organizer','dreamer','dreamer'])
        self.assertNotIn('aspirations',str(self.calls[0]))
        self.assertNotIn('maxItems',self.calls[0][3]['properties']['passages']['anyOf'][1])
        self.assertTrue(all('created' not in str(c[2]) for c in self.calls))
        for _,_,payload,_ in self.calls:
            if 'items' in payload:
                self.assertEqual(payload['items'],[dict(id=1,value='I drew the chart.')])

    def test_reconsider_without_backfeeding_or_counting_duplicates(self):
        first=self.build(); self.select=[1]; self.calls.clear()
        second=self.build(first)
        self.assertEqual(first['journal'],second['journal'])
        self.assertEqual(second['themes'],{'theme_01':1})
        self.assertNotIn('Drawing choices',str(self.calls[0]))
        self.assertNotIn(self.notes[0],str(self.calls[0]))
        self.notes=[];self.select=[]
        third=self.build(second)
        self.assertFalse(third['themes']);self.assertEqual(third['journal'],first['journal'])
        for k in FOUNDATIONS:
            self.assertEqual(self.build(kind=k)['fields'],dict.fromkeys(FOUNDATIONS[k]))

    def test_bad_index_or_corrupted_citation_aborts(self):
        c=self.build();c['journal'][0]['citations']=[2]
        with self.assertRaises(ValueError):self.build(c)
        for self.select in [[3],[2,2],[1.0]]:
            with self.assertRaises(ValueError):self.build()

    def test_title_is_verified_and_veto_does_not_delete_journal(self):
        original=self.send
        def reject(role,prompt,data,schema):
            if data.get('question')==hybrid.THEME:
                self.assertIn('Drawing choices:',data['answer'])
                return '{"verdict":"unsupported"}'
            return original(role,prompt,data,schema)
        self.brain.routes.callback=reject
        c=self.build();self.assertFalse(c['themes']);self.assertEqual(len(c['journal']),2)

    def test_refuse_duplicate_or_missing_partition_members(self):
        original=self.send
        def invalid(role,prompt,data,schema):
            if 'entries' in data:return '{"groups":[{"title":"A","members":[1,1]}]}'
            return original(role,prompt,data,schema)
        self.brain.routes.callback=invalid
        with self.assertRaisesRegex(ValueError,'partition'):self.build()

    def test_long_candidate_pool_reaches_last_and_respects_card_limit(self):
        seen=[]
        def choose(role,prompt,data,schema):
            seen.extend(i['number'] for i in data['candidates'])
            return json.dumps(dict(selected=[i['number'] for i in data['candidates'][-15:]]))
        self.brain.routes.callback=choose
        candidates=[dict(number=i,title=f'label {i}',text='I noticed it.') for i in range(100)]
        chosen=hybrid._select(self.brain,candidates,{},lambda:None)
        self.assertEqual(set(seen),set(range(100)));self.assertEqual(len(chosen),len(THEMES))
        self.assertEqual(chosen[-1]['number'],99)

    def test_publication_failure_owner_only_projection_and_withdrawal(self):
        self.assertTrue(self.put('one','I drew the chart.',subject='kite',perspective='self',origin='self'))
        worker=learning.Worker(self.store,Script(),self.model)
        worker.step();worker.models=self.brain
        with patch.object(self.brain,'score',return_value=(50,False)):
            self.assertEqual(dreaming.consolidate(worker),1)
            with self.store.connection() as db:
                card=recall.card(db,'kite','soul')
            self.assertIn(self.notes[1],str(card));self.assertNotIn(self.notes[0],str(card))
            self.select=[99]
            with self.assertRaises(ValueError):dreaming.consolidate(worker)
            self.assertEqual(self.rows('SELECT count(*) FROM memories WHERE kind="card"'),[(1,)])
        ms.withdraw(self.store,'one')
        self.assertFalse(self.rows("SELECT id FROM memories WHERE state='current'"))
        verify.verify(self.root)

    def test_reopen_checks_private_and_public_lineage(self):
        c=self.build()
        verify._card(c,'soul',{1})
        with self.assertRaises(RuntimeError):verify._card(c,'person',{1})
        with self.assertRaises(RuntimeError):verify._card(c,'soul',{1,2})
        c['themes']['theme_01']=1
        with self.assertRaises(RuntimeError):verify._card(c,'soul',{1})
        c['journal'][0]['citations']=[11]
        with self.assertRaises(RuntimeError):verify._card(c,'soul',{1})

    def test_gerund_withdrawal_uses_selector_not_free_writing(self):
        items=[dict(id=1,value='The human gave permission for one line.',created='2026-12-01'),
               dict(id=2,value='The human wants questions, never rewriting any line.',created='2026-12-02')]
        readings=[dict(id=x['id'],value=x['value']) for x in items]
        original=self.send
        for chosen in (0,2):
            def answer(role, prompt, data, schema, chosen=chosen):
                if 'restriction' in schema['properties']:return json.dumps(dict(restriction=chosen))
                if 'current' in schema['properties']:return '{"current":true}'
                self.assertNotIn('boundaries',data['questions'])
                return original(role,prompt,data,schema)
            self.brain.routes.callback=answer
            fields,refs=hybrid._foundation(self.brain,'person',readings,items,lambda:None)
            self.assertEqual(fields['boundaries'],items[1]['value'] if chosen else None)
            self.assertEqual(refs,{'boundaries':[2]} if chosen else {})

    def test_snippet_indirect_grant(self):
        self.assertRegex('I asked; they said “just that one”; I revised it.',hybrid.GRANT)
