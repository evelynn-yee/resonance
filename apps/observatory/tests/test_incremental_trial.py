"""Synthetic-only cache safety. No provider calls."""
import json
import os
import unittest
from unittest.mock import Mock, patch

from observatory import llama, memory_inference as mi, memory_models as mm
from incremental_trial import Trial


class Reuse(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, clear=True, LLAMA_ORIGIN='http://localhost'))
        self.role = mi.Interpreter(provider='llama', model='writer')
        self.gen = Mock(return_value='{"citations":[],"value":null}')
        profile = llama.Profile(url='http://localhost', model='scorer')
        self.model = Trial(self.role, profile, reflector=self.role, generate=self.gen)
        self.deck = [dict(id=i, value=f'I walked to park {i}.', created='2026-01-01')
                     for i in range(1, 65)]

    def reflect(self, space='alpha', who='willow', field='likes', refresh=False, checkpoint=None):
        with self.model.cycle(space, refresh=refresh):
            self.model.select(who)
            self.model.reflect('soul', field, self.deck, checkpoint=checkpoint)
        return self.model.hits

    def test_all_inputs_even_when_the_summary_cites_nothing(self):
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.reflect(), 2)
        self.assertEqual(self.gen.call_count, 2)
        self.deck[2]['value'] = 'I rode the bus instead.'
        self.assertEqual(self.reflect(), 1)
        self.deck[2], self.deck[3] = self.deck[3], self.deck[2]
        self.assertEqual(self.reflect(), 1)
        self.deck.pop(2)
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.reflect(refresh=True), 0)

    def test_never_cross_scopes_or_changed_prompts_or_models(self):
        self.reflect()
        self.assertEqual(self.reflect(space='beta'), 0)
        self.assertEqual(self.reflect(who='ash'), 0)
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.reflect(field='dislikes'), 0)
        self.assertEqual(self.reflect(), 0)
        self.model.reflector = self.role.model_copy(update={'model':'replacement'})
        self.assertEqual(self.reflect(), 0)
        with patch.object(mm, 'COMMON', mm.COMMON + 'New revision.'):
            self.assertEqual(self.reflect(), 0)

    def test_no_interrupted_or_uncommitted_reuse(self):
        self.reflect()
        with self.assertRaises(InterruptedError):
            self.reflect(checkpoint=Mock(side_effect=InterruptedError))
        self.assertEqual(self.reflect(), 0)
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            with self.model.cycle('alpha'):
                self.model.select('willow')
                self.model.reflect('soul', 'likes', self.deck)
                raise ValueError('cancelled')
        self.assertEqual(self.reflect(), 0)
        with patch.dict(os.environ, LLAMA_ORIGIN='http://elsewhere'), self.assertRaises(llama.Failure):
            self.reflect()
        self.assertEqual(self.reflect(), 0)

    def test_invalid_batch_never_seeds_the_next_cycle(self):
        self.gen.side_effect = [self.gen.return_value, '{"citations":[10000],"value":"No."}']
        with self.assertRaises(ValueError):
            self.reflect()
        self.gen.side_effect = None
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.gen.call_count, 4)

    def test_bounded_storage_and_cold_outside_cycle(self):
        self.model.LIMIT = 1
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.reflect(), 1)
        self.gen.reset_mock()
        self.model.reflect('soul', 'likes', self.deck)
        self.assertEqual(self.gen.call_count, 2)

    def test_transport_change_and_disabled_direct_route(self):
        self.reflect()
        self.model.generate = Mock(return_value=self.gen.return_value)
        self.assertEqual(self.reflect(), 0)
        self.assertEqual(self.model.generate.call_count, 2)
        role = mi.Interpreter(provider='openai', model='fictional')
        with patch.object(mi, 'generate', return_value=self.gen.return_value) as direct:
            self.model = Trial(role, self.model.profile, reflector=role, external=direct)
            with patch.dict(os.environ, ENABLE_OPENAI='yes', OPENAI_API_KEY='fixture'):
                self.assertEqual(self.reflect(), 0)
                self.assertEqual(self.reflect(), 2)
            with self.assertRaises(llama.Failure):
                self.reflect()
            self.assertEqual(direct.call_count, 2)

    def test_no_final_decision_is_cached(self):
        def generate(role, prompt, payload, schema):
            if mm.REDUCE_FIELD in prompt:
                return json.dumps(dict(value='A walk.', citations=[payload['items'][0]['id']]))
            if 'evidence' in schema['properties']:
                return '{"evidence":true}'
            if 'value' in schema['properties']:
                return '{"value":"I walked.","citations":[1,33]}'
            if 'events' in schema['properties']:
                return '{"events":"multiple"}'
            return '{"verdict":"supported"}'
        self.gen.side_effect = generate
        self.reflect(field='observed_patterns')
        expected = self.gen.call_args_list[2:]
        self.gen.reset_mock()
        self.assertEqual(self.reflect(field='observed_patterns'), 2)
        self.assertEqual(self.gen.call_args_list, expected)
        self.assertEqual(len(expected), 4)
