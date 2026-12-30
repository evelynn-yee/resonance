"""Offline role separation. No real credentials or transport."""
import json
import unittest
from unittest.mock import patch

from observatory import llama, memory_inference as mi, memory_models as mm, memory_worker as cli


class DreamRoutes(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='small')
        self.enterContext(patch.dict('os.environ', clear=True, LLAMA_ORIGIN=self.profile.url))
        self.local = self.enterContext(patch.object(llama, 'generate', side_effect=AssertionError))
        self.gateway = self.enterContext(patch.object(cli, 'gateway', side_effect=AssertionError))
        self.direct = self.enterContext(patch.object(mi, 'generate', side_effect=AssertionError))
        self.items = [dict(id=i, value=f'I walked in park {i}.', created='2026-01-01')
                      for i in range(1, mm.MAX_BATCH + 2)]

    def test_distinct_roles_cover_reduction_review_and_omissions(self):
        brain = cli.models(self.profile, 'openai/medium', 'openai/large', use_gateway=True)
        self.gateway.side_effect = [
            '{"interpretation":"I walked in park 1."}',
            '{"citations":[1,2],"value":"Two walks."}',
            json.dumps(dict(citations=[len(self.items)], value='Another walk.')),
            '{"evidence":true}', '{"value":"I walked in parks.","citations":[1,2]}',
            '{"verdict":"supported"}', '{"verdict":"supported"}', '{"events":"multiple"}']
        self.local.side_effect = ['{"fit":"supported","safe":true}',
                                  '{"salience":25,"redundant":false}']
        reading = brain.interpret('Original report: walk in park 1.', 'self')
        self.assertEqual(brain.assess('Original report: walk in park 1.', reading), 'keep')
        self.assertEqual(brain.score(self.items[0], []), (25, False))
        self.assertEqual(brain.reflect('soul', 'observed_patterns', self.items),
                         ('I walked in parks.', [1, 2]))
        intake, *dream = self.gateway.call_args_list
        self.assertEqual(intake.args[0].model, 'medium')
        self.assertEqual(intake.args[2], {'memory': 'Original report: walk in park 1.'})
        self.assertEqual(len(dream), 7)
        for entry in dream:
            self.assertEqual(entry.args[0].model, 'large')
            self.assertNotIn('Original report: walk in park 1.', str(entry.args))
            self.assertNotIn('2026-01-01', str(entry.args))
        self.assertEqual([c.args[0].model for c in self.local.call_args_list], ['small'] * 2)
        self.direct.assert_not_called()

    def test_dream_only_gateway_cannot_receive_intake_or_fall_back(self):
        brain = cli.models(self.profile, 'llama/medium', 'openai/large', use_gateway=True)
        self.local.side_effect = ['{"interpretation":"Park."}']
        self.assertEqual(brain.interpret('Park.', 'self'), 'Park.')
        self.gateway.assert_not_called()
        self.gateway.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            brain.reflect('soul', 'likes', self.items[:1])
        self.local.assert_called_once()
        self.direct.assert_not_called()

    def test_local_dream_is_explicit_even_when_intake_is_external(self):
        brain = cli.models(self.profile, 'openai/medium', 'llama/large', use_gateway=True)
        self.local.side_effect = ['{"evidence":false}']
        self.assertIsNone(brain.reflect('soul', 'likes', self.items[:1]))
        self.assertEqual(self.local.call_args.args[0].model, 'large')
        self.gateway.assert_not_called()

    def test_invalid_role_or_transport_stops_before_use(self):
        for spec in ('', 'openai', 'openai/', 'unknown/model', 'llama/other'):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                cli.models(self.profile, 'llama/intake', spec, use_gateway=True)
        with self.assertRaises(ValueError):
            mm.Models(mi.Interpreter(provider='llama', model='intake'), self.profile,
                      reflector=mi.Interpreter(provider='openai', model='dream'))
        self.local.assert_not_called()
        self.gateway.assert_not_called()
        self.direct.assert_not_called()

    def test_separate_intake_check_cannot_override_guard_or_use_dream_role(self):
        brain = cli.models(self.profile, 'openai/medium', 'openai/large', use_gateway=True,
                           fit_with_interpreter=True)
        self.gateway.side_effect = ['{"fit":"supported","safe":true}',
                                    '{"fit":"supported","safe":false}',
                                    '{"fit":"contradicted","safe":true}',
                                    '{"fit":"supported","safe":true}', TimeoutError]
        self.assertEqual(brain.assess('One book.', 'One book.'), 'keep')
        self.assertEqual(brain.assess('One book.', 'One book.'), 'review')
        self.assertEqual(brain.assess('One book.', 'Two books.'), 'review')
        self.assertEqual(brain.assess('One book.', '22 books.'), 'review')
        with self.assertRaises(TimeoutError):
            brain.assess('One book.', 'One book.')
        for c in self.gateway.call_args_list:
            self.assertEqual(c.args[0].model, 'medium')
            self.assertEqual(set(c.args[2]), {'memory', 'interpretation'})
            self.assertEqual(c.args[3], mm.CHECK)
        self.local.assert_not_called()
