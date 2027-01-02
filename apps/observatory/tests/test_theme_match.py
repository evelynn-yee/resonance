"""Scripted model decisions exercise the actual worker, not model accuracy."""
import json
from model_fixture import models
from unittest.mock import patch

from observatory import (dreaming, foundations, incremental, learning, llama, memory_store as ms,
                         recall, theme_match as tm, verify)
from test_memory_first import Setup, Script


class SemanticThemes(Setup):
    def setUp(self):
        super().setUp()
        profile = llama.Profile(url='http://localhost',model='local',context=16384)
        self.brain = models(profile,'llama/organizer','llama/reflector',
                                          policy=incremental.Policy('fixture',3,80))
        self.brain.routes.callback = self.answer
        self.worker = learning.Worker(self.store,self.brain,self.model,dream_interval=1,semantic_themes=True)
        self.intake = learning.Worker(self.store,Script(),self.model)
        self.notes = [('Night sky','They enjoy observing the sky.'),('Stargazing','They like stargazing.')]
        self.judgments, self.calls = {},[]
        self.decision = 'equivalent'
        self.current = 'neither'
        self.veto = False

    def answer(self, role, prompt, data, schema):
        keys = schema['properties']
        self.calls.append((role.model,prompt,data))
        if prompt.endswith(tm.COMPARE):
            result = {k:self.judgments.get((v['left'].split(':')[0],v['right'].split(':')[0]),self.decision)
                      for k,v in data.items()}
        elif prompt.endswith(tm.RESOLVE) or 'current' in keys:
            result = dict(current=self.current)
        elif 'salience' in keys:
            result = dict(salience=50,redundant=False)
        elif 'passages' in keys:
            result = dict(passages=[dict(value=text,citations=[item['id']])
                                    for (_,text),item in zip(self.notes,data['items'])] or None)
        elif 'verdict' in keys:
            result = dict(verdict='unsupported' if self.veto and data.get('question')==tm.JOINT else 'supported')
        elif 'questions' in data:
            result = dict.fromkeys(keys)
        elif 'groups' in keys:
            result = dict(groups=[dict(title=self.notes[i][0],members=[entry['number']])
                                  for i,entry in enumerate(data['entries'])])
        elif 'selected' in keys:
            result = dict(selected=[item['number'] for item in data['candidates']])
        else:
            raise AssertionError(keys)
        return json.dumps(result)

    def ingest(self):
        for i,(_,text) in enumerate(self.notes):
            self.assertTrue(self.put(f'e{i}',text))
            self.intake.step()

    def save(self, *themes, previous=0, subject='fern',kind='person'):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            foundations.save(db,foundations.Edit(subject=subject,kind=kind,previous=previous,fields={},
                             themes=[dict(label=k,value=v) for k,v in themes]))

    def read(self):
        with self.store.connection() as db:
            return foundations.describe(db,'fern','person')

    def card(self):
        return json.loads(self.rows("SELECT body FROM memories WHERE kind='card' AND state='current'")[0][0])

    def comparisons(self):
        return [data for _,prompt,data in self.calls if prompt.endswith(tm.COMPARE)]

    def test_equivalent_warm_reuse_periodic_split_and_distinct(self):
        self.ingest()
        self.assertEqual(dreaming.due(self.worker,1),1)
        self.assertEqual(self.card()['themes'],{'theme_01':1})
        self.assertEqual(len(self.card()['journal']),2)
        self.assertEqual(len(self.comparisons()),1)
        self.decision = 'distinct'
        for tick in (2,3):
            self.assertEqual(dreaming.due(self.worker,tick),0)
            self.assertEqual(self.brain.theme_hits,1)
        self.assertEqual(dreaming.due(self.worker,4),1)
        self.assertEqual(self.brain.theme_hits,0)
        self.assertEqual(len(self.comparisons()),2)
        self.assertEqual(len(self.card()['themes']),2)
        verify.verify(self.root)

    def test_adjacent_is_not_duplicate_even_with_identical_vectors(self):
        self.notes[1] = ('Astrophotography','They photograph the moon.')
        self.decision = 'distinct'
        self.ingest()
        dreaming.consolidate(self.worker)
        self.assertEqual(len(self.comparisons()),1)
        self.assertEqual(len(self.card()['themes']),2)

    def test_complement_preserves_both_links_and_withdrawal_retires_whole_card(self):
        self.notes = [('Star charts','They draw sky maps.'),('Chart tools','They use pencils on sky maps.')]
        self.decision = 'complementary'
        self.ingest()
        dreaming.consolidate(self.worker)
        card = self.card()
        self.assertEqual(card['themes'],{'theme_01':[1,2]})
        self.assertEqual(card['citations']['theme_01'],[1,2])
        self.assertEqual(card['fields']['theme_01'],'Star charts: They draw sky maps. They use pencils on sky maps.')
        verify.verify(self.root)
        for corrupt in ([1,1],[2,1],[1],[1,3],True):
            card['themes']['theme_01'] = corrupt
            with self.assertRaises(RuntimeError):
                verify._card(card,'person',{1,2})
        ms.withdraw(self.store,'e1')
        with self.store.connection() as db:
            self.assertFalse(recall.card(db,'fern','person'))
        verify.verify(self.root)

    def test_joint_review_veto_does_not_erase_either(self):
        self.decision,self.veto = 'complementary',True
        self.ingest()
        dreaming.consolidate(self.worker)
        self.assertEqual(len(self.card()['themes']),2)
        self.assertTrue(any(data.get('question')==tm.JOINT for _,_,data in self.calls))

    def test_evolution_requires_direction_and_conflict_withholds_if_unresolved(self):
        self.notes = [('Coffee','They preferred coffee.'),('Tea','They now prefer tea over coffee.')]
        self.ingest()
        self.decision = 'evolution'
        dreaming.consolidate(self.worker)
        self.assertEqual(len(self.card()['themes']),2)
        self.current = 'right'
        dreaming.consolidate(self.worker)
        self.assertEqual(self.card()['themes'],{'theme_01':2})
        self.decision,self.current = 'conflict','neither'
        dreaming.consolidate(self.worker)
        self.assertEqual(self.brain.theme_hits, 1)
        self.assertEqual(len(self.card()['themes']), 2)
        dreaming.consolidate(self.worker, rebuild=True)
        self.assertEqual(self.brain.theme_hits, 0)
        self.assertFalse(self.card()['themes'])
        self.assertEqual(len(self.card()['journal']),2)
        self.assertTrue(all(len(d['items'])==2 for _,p,d in self.calls if p.endswith(tm.RESOLVE)))

    def test_reversible_authored_duplicates_even_before_first_receipt(self):
        self.save(('Astronomy','I enjoy stargazing.'),('Skywatching','I like stargazing.'))
        self.save(('Sky','I like stargazing.'),subject='kite',kind='soul')
        self.assertEqual(dreaming.due(self.worker,1),0)
        state = self.read()
        self.assertEqual(state['retired'],{'theme:skywatching':'duplicate'})
        self.assertEqual(len(state['current']),1)
        self.assertEqual(len(state['themes']),2)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][0],'local')
        self.assertFalse(self.rows('SELECT 1 FROM memories'))
        self.assertFalse(self.rows('SELECT 1 FROM memory_vectors'))
        self.save(('Skywatching','I like stargazing.'),previous=state['version'])
        self.assertIn('Skywatching',str(self.read()['current']))
        self.assertFalse(self.read()['retired'])
        verify.verify(self.root)

    def test_foundation_after_unchanged_learned_card_is_not_evidence(self):
        self.notes = self.notes[:1]
        self.ingest()
        dreaming.due(self.worker,1)
        self.save(('CANARY','They like watching the sky.'))
        self.assertEqual(dreaming.due(self.worker,2),0)
        self.assertEqual(self.read()['retired'],{'theme:canary':'developed'})
        self.assertNotIn('CANARY',str(self.rows('SELECT body FROM memories')))
        self.assertEqual([role for role,prompt,data in self.calls if 'CANARY' in str(data)],['local'])
        ms.withdraw(self.store,'e0')
        self.assertFalse(self.read()['current'])
        verify.verify(self.root)

    def test_disabled_or_unrelated_or_held_no_comparison(self):
        self.save(('Astronomy','I study stars.'),('Hiking','They climb hills.'))
        dreaming.consolidate(self.worker)
        self.assertFalse(self.calls)  # orthogonal synthetic vectors
        self.worker.semantic_themes = False
        self.save(('Sky','They observe the sky.'),('Skywatch','They observe the sky.'),previous=self.read()['version'])
        dreaming.consolidate(self.worker)
        self.assertFalse(self.calls)
        self.worker.semantic_themes = True
        self.assertTrue(self.put('e1','unsure'))
        self.intake.step()
        dreaming.consolidate(self.worker)
        self.assertFalse(self.calls)

    def test_no_transitive_suppression_and_no_flattening_qualifiers(self):
        self.notes += [('Sky','They watch the sky.'),('Occasions','They only watch at dusk.')]
        self.judgments['Night sky','Sky'] = 'distinct'
        self.ingest()
        dreaming.consolidate(self.worker)
        self.assertEqual(list(self.card()['themes'].values()),[1,3,4])

    def test_edit_invalidates_comparison_and_bad_reply_rolls_back(self):
        self.save(('Sky','Evening sky.'),('Twilight','Sky in the evening.'))
        dreaming.due(self.worker,1)
        self.save(('Sky','Morning sky.'),('Twilight','Sky in the evening.'),previous=self.read()['version'])
        before = self.read()
        self.decision = 'invented'
        with self.assertRaisesRegex(ValueError,'response shape'):
            dreaming.due(self.worker,2)
        self.assertEqual(self.read(),before)
        self.assertEqual(len(self.comparisons()),2)
        self.assertFalse(self.brain._previous)
        self.assertTrue(self.brain.blocked)

    def test_separate_scopes_budget_and_atomic_publication(self):
        for kind in ('person','relationship'):
            self.save(*self.notes,kind=kind)
        self.brain.policy = incremental.Policy('fixture',3,1)
        with self.assertRaises(incremental.DreamBudgetExceeded):
            dreaming.due(self.worker,1)
        self.assertEqual(self.brain.calls,1)
        self.assertEqual(len(self.read()['current']),2)
        self.assertFalse(self.brain._previous)
        self.brain.policy = incremental.Policy('fixture',3,2)
        dreaming.consolidate(self.worker,clock=1)
        self.assertEqual(self.brain.calls,2)
        self.assertEqual(len(self.read()['current']),1)
        dreaming.due(self.worker,2)
        self.assertEqual(self.brain.theme_hits,2)
        self.assertEqual(self.brain.calls,0)

    def test_bad_vector_never_silently_suppresses_a_theme(self):
        self.save(*self.notes)
        with patch.object(self.model,'embed',return_value=[[1,0],[0,1,0]]):
            with self.assertRaisesRegex(ValueError,'Incompatible theme vectors'):
                dreaming.consolidate(self.worker)
        self.assertFalse(self.calls)
        self.assertFalse(self.read()['retired'])

    def test_edit_during_comparison_discards_plan(self):
        self.save(*self.notes)
        version = self.read()['version']
        answer = self.brain.routes.callback
        def change(*args):
            self.save(('New','A different idea.'),previous=version)
            return answer(*args)
        self.brain.routes.callback = change
        with self.assertRaises(dreaming.SourceRace):
            dreaming.consolidate(self.worker)
        self.assertIn('different idea',str(self.read()['current']))
        self.assertFalse(self.read()['retired'])
        self.assertFalse(self.brain._previous)

    def test_historical_learned_claim_cannot_retire_authored_change(self):
        self.notes = [('Beverages','They formerly preferred coffee.')]
        self.ingest()
        self.save(('Morning drink','They now prefer tea instead of coffee.'))
        self.current = 'left'  # Even an erroneous winner must not settle chronology.
        for decision in ('evolution','conflict','equivalent'):
            self.decision = decision
            dreaming.consolidate(self.worker)
            self.assertFalse(self.read()['retired'])
            self.assertIn('now prefer tea',str(self.read()['current']))
        self.assertEqual(len(self.card()['journal']),1)
        ms.withdraw(self.store,'e0')
        self.assertIn('now prefer tea',str(self.read()['current']))
        verify.verify(self.root)

    def test_mixed_direction_needs_explicit_text_original_and_authored_comparator(self):
        role = self.brain.authored_comparator.model_copy(update={'model':'author-only'})
        self.brain.routes.roles['authored_comparison'] = self.brain.authored_comparator = role
        self.notes = [('Morning drink','They now prefer tea instead of coffee.')]
        self.ingest()
        self.save(('CANARY','They previously preferred coffee.'))
        self.decision = 'conflict'
        for verdict in ('neither','right','left'):
            self.current = verdict
            dreaming.consolidate(self.worker)
            self.assertEqual(self.read()['retired'], {'theme:canary':'developed'} if verdict=='left' else {})
        self.assertNotIn('CANARY',str(self.rows('SELECT body FROM memories')))
        checks = [data for _,prompt,data in self.calls if prompt.endswith(tm.AUTHORED_DIRECTION)]
        self.assertEqual(len(checks),3)
        self.assertTrue(all(set(data)=={'left','right'} for data in checks))
        self.assertTrue(all(role=='author-only' and prompt.endswith((tm.COMPARE,tm.AUTHORED_DIRECTION))
                            for role,prompt,data in self.calls if 'CANARY' in str(data)))
        verify.verify(self.root)

    def test_comparator_cannot_manufacture_direction_from_undated_reading(self):
        self.notes = [('Morning drink','They prefer tea.')]
        self.ingest()
        self.save(('Other drink','They previously preferred coffee.'))
        self.decision, self.current = 'evolution','left'
        # Even with positive model reviews, the claimed 'now' isn't in the source.
        self.notes = [('Morning drink','They now prefer tea.')]
        dreaming.consolidate(self.worker)
        self.assertFalse(self.read()['retired'])
        self.assertIn('previously preferred coffee',str(self.read()['current']))
        self.assertTrue(self.comparisons())

    def test_learned_resolution_rejects_historical_winner_in_either_order(self):
        old, new = ('Coffee','They formerly preferred coffee.'), ('Tea','They now prefer tea.')
        for left,right in ((old,new),(new,old)):
            entries = [dict(text=text,refs=[i]) for i,(_,text) in enumerate((left,right))]
            readings = [dict(id=i,value=e['text']) for i,e in enumerate(entries)]
            for winner in ('left','right'):
                with patch.object(self.brain,'_call',return_value=dict(current=winner)):
                    answer = tm._resolve(self.brain,*entries,readings,lambda:None)
                self.assertEqual(answer,winner if (left==new)==(winner=='left') else 'neither')
