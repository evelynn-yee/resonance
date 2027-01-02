"""Test recovery and theme numbering through actual notebook publication."""
import json
from model_fixture import models
from observatory import dreaming, learning, llama, memory_store, verify
from test_memory_first import Setup, Script


class Continuity(Setup):
    def setUp(self):
        super().setUp()
        profile = llama.Profile(url='http://localhost', model='local', context=16384)
        self.worker = learning.Worker(self.store, Script(), self.model)
        for i,text in enumerate(['They draw maps.', 'They play chess.', 'They paint skies.'], 1):
            self.assertTrue(self.put('e'+str(i), text))
            self.worker.step()
        self.brain = models(profile, 'llama/local', reflection_limit=40)
        self.brain.routes.callback = self.respond
        self.worker.models = self.brain
        self.passages = [dict(value=text, citations=[i]) for i, text in (
            (1,'They draw maps.'), (1,'They sketch maps.'), (2,'They play chess.'),(3,'They paint skies.'))]
        self.inputs = []
        self.veto = None

    def respond(self, role, prompt, data, schema):
        keys = schema['properties']
        if 'salience' in keys:
            return '{"salience":40,"redundant":false}'
        self.inputs.append(data)
        if 'passages' in keys:
            return json.dumps(dict(passages=self.passages))
        if 'questions' in data:
            return json.dumps(dict.fromkeys(keys))
        if 'verdict' in keys:
            reject = data['answer'] == self.veto and data['items'][0]['id'] == 1
            return json.dumps(dict(verdict='unsupported' if reject else 'supported'))
        if 'duplicates' in keys:
            return '{"duplicates":[{"earlier":1,"later":2}]}'
        if 'groups' in keys:
            return json.dumps(dict(groups=[dict(title='Activities',members=[e['number'] for e in data['entries']])]))
        if 'selected' in keys:
            return json.dumps(dict(selected=[data['candidates'][-1]['number']]))
        raise AssertionError(keys)

    def card(self):
        row, = self.rows("SELECT body FROM memories WHERE kind='card' AND state='current'")
        return json.loads(row[0])

    def retire(self):
        self.assertEqual(dreaming.consolidate(self.worker), 1)
        self.assertEqual(len(self.card()['journal']), 4)
        self.assertEqual(self.card()['themes'], {'theme_01':4})
        self.assertEqual([x['number'] for x in next(r['candidates'] for r in self.inputs if 'candidates' in r)], [1,3,4])
        memory_store.withdraw(self.store, 'e2')
        self.assertFalse(self.rows("SELECT id FROM memories WHERE kind='card' AND state='current'"))
        self.inputs.clear()
        self.passages = None

    def test_full_rebuild_rechecks_the_current_journal_and_preserves_history(self):
        self.assertEqual(dreaming.consolidate(self.worker), 1)
        original = self.card()
        self.passages = None
        self.veto = 'They paint skies.'
        self.assertEqual(dreaming.consolidate(self.worker), 0)
        self.assertEqual(dreaming.consolidate(self.worker, rebuild=True), 1)
        self.assertNotIn('skies', str(self.card()))
        self.assertEqual(len(self.card()['journal']), 3)
        old, = self.rows("SELECT body FROM memories WHERE kind='card' AND state='retired'")
        self.assertEqual(json.loads(old[0]), original)
        verify.verify(self.root)

    def test_surviving_entries_rechecked_and_reindexed_without_old_theme(self):
        self.retire()
        self.assertEqual(dreaming.consolidate(self.worker), 1)
        card = self.card()
        self.assertEqual(card['inputs'], [1,3])
        self.assertEqual(card['themes'], {'theme_01':3})
        self.assertEqual(card['citations']['theme_01'], [3])
        self.assertNotIn('chess', str(self.inputs))
        self.assertNotIn('Activities', str(self.inputs[0]))
        self.assertEqual(len([r for r in self.inputs if r.get('answer')=='They paint skies.']),2)
        self.assertEqual(len(self.inputs),self.brain.calls)
        verify.verify(self.root)

    def test_omission_veto_blocks_return_even_if_cited_source_survives(self):
        self.retire()
        self.veto = 'They paint skies.'
        self.assertEqual(dreaming.consolidate(self.worker), 1)
        self.assertNotIn('skies', str(self.card()))
        self.assertNotIn('chess', str(self.card()))
        self.assertEqual(len(self.card()['journal']),2)
        verify.verify(self.root)

    def test_hybrid_does_not_turn_assignments_into_self_chosen_values(self):
        from observatory import hybrid
        readings = [dict(id=1, value='They requested a story; I chose the orchard.'),
                    dict(id=2, value='They asked another question.')]
        for question in (hybrid.JOURNAL, hybrid.THEME, hybrid.QUESTIONS['values']):
            for text, expected in [('I volunteered to tell stories.', None),
                                   ('They requested a story; I chose the orchard.', 'supported')]:
                with self.subTest(question=question, text=text):
                    self.inputs.clear()
                    verdict = hybrid._review(self.brain, readings, text, [1], question, True, lambda: None)
                    self.assertEqual(verdict, expected)
                    self.assertEqual([r['items'] for r in self.inputs], [[readings[0]], [readings[1]]])
