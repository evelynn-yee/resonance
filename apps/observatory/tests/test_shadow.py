import json
import os
import unittest
from unittest.mock import patch

from observatory import card_models, llama, shadow


READING = dict(route='preferences', interpretation='The speaker likes rain.')
SCORE = dict(E=0, R=0, P=0, D=0, N=0, V=2, F=0, challenge=False, seed=False,
             uncertain=False, why='Practical value.', fit='supported')


class ShadowTest(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='scorer', output=shadow.JOINT)
        self.role = card_models.Role(provider='openai', model='interpreter')
        self.turn = dict(agent='a', sender='s', event='one', role='user', text='I like rain.',
                         authorized=True, veto=False)
        env = patch.dict(os.environ, LLAMA_ORIGIN=self.profile.url)
        env.start()
        self.addCleanup(env.stop)

    def make(self, generate, **opts):
        s = shadow.Shadow(self.profile, 'a', 's', interpreter=self.role, generate=generate, **opts)
        self.addCleanup(s.finish)
        return s

    def run_one(self, reading, score, **change):
        s = self.make(lambda *args: reading)
        with patch.object(llama, 'generate', return_value=score):
            self.assertTrue(s.observe(**(self.turn | change)))
            return s.finish()['one']

    def test_denied_and_repeated(self):
        with patch.object(card_models, 'generate', return_value=json.dumps(READING)) as interpreter, \
                patch.object(llama, 'generate', side_effect=RuntimeError) as score:
            s = self.make(interpreter, limit=1)
            for change in [dict(veto=True), dict(authorized=False), dict(agent='b'), dict(sender='t'),
                           dict(role='assistant'), dict(text='Observatory · echo'), dict(text='')]:
                self.assertFalse(s.observe(**(self.turn | change)))
            interpreter.assert_not_called()
            score.assert_not_called()
            self.assertTrue(s.observe(**self.turn))
            self.assertFalse(s.observe(**self.turn))
            self.assertFalse(s.observe(**(self.turn | dict(event='two'))))
            self.assertEqual(s.finish()['one']['action'], 'REVIEW')
            self.assertEqual(score.call_count, 1)
            self.assertEqual(interpreter.call_count, 1)
            self.assertFalse(s.observe(**self.turn))

    def test_no_implicit_endpoint_or_raw_only_profile(self):
        with patch.dict(os.environ, LLAMA_ORIGIN=''), self.assertRaises(ValueError):
            self.make(lambda: None)
        with patch.dict(os.environ, ENABLE_OPENAI=''), self.assertRaises(ValueError):
            self.make(None)
        self.profile = llama.Profile(url='http://localhost', model='old')
        with self.assertRaises(ValueError):
            self.make(lambda: None)

    def test_order_and_exact_inputs(self):
        calls = []
        def interpret(role, prompt, data, schema):
            calls.append((role, data))
            return json.dumps(READING)

        def score(profile, message):
            calls.append((profile, json.loads(message)))
            return json.dumps(SCORE)

        s = self.make(interpret)
        with patch.object(llama, 'generate', side_effect=score):
            self.assertTrue(s.observe(**self.turn))
            result = s.finish()['one']
        text = self.turn['text']
        self.assertEqual(calls, [(self.role, {'memory': text}),
                                 (self.profile, {'memory': text, 'interpretation': READING['interpretation']})])
        self.assertEqual(result['salience'], 'KEEP')
        self.assertEqual(result['fit'], 'supported')
        self.assertEqual(result['proposal'], {'field': 'preferences', 'value': text})

    def test_fit_is_not_importance(self):
        for fit in ('contradicted', 'unclear'):
            result = self.run_one(json.dumps(READING), json.dumps(dict(SCORE, fit=fit)))
            self.assertEqual((result['salience'], result['fit'], result['action']), ('KEEP', fit, 'REVIEW'))
            self.assertIsNone(result['proposal'])
        result = self.run_one(json.dumps(READING), json.dumps(dict(SCORE, V=0)))
        self.assertEqual((result['salience'], result['action']), ('PASS', 'PASS'))
        self.assertIsNone(result['proposal'])
        result = self.run_one(json.dumps(READING), json.dumps(SCORE), text='Only when I ask.')
        self.assertEqual(result['action'], 'REVIEW')
        self.assertIsNone(result['proposal'])
        result = self.run_one(json.dumps(READING), json.dumps(dict(SCORE, challenge=True, fit='contradicted')))
        self.assertTrue(result['protected'])
        self.assertEqual(result['action'], 'REVIEW')

    def test_no_raw_fallback(self):
        for data in [None, {}, dict(READING, extra=True), dict(READING, interpretation=' '),
                     dict(READING, interpretation='x'*421), dict(READING, route='learn')]:
            with patch.object(llama, 'generate') as score:
                s = self.make(lambda *args: json.dumps(data))
                self.assertTrue(s.observe(**self.turn))
                self.assertEqual(s.finish()['one']['action'], 'REVIEW')
                score.assert_not_called()

    def test_malformed_joint_score(self):
        for reply in ['{}', json.dumps(dict(SCORE, fit='yes')), json.dumps(dict(SCORE, extra='yes')),
                      json.dumps({k: v for k, v in SCORE.items() if k != 'fit'}),
                      json.dumps(SCORE)[:-1] + ',"fit":"supported"}', json.dumps(dict(SCORE, F=True))]:
            result = self.run_one(json.dumps(READING), reply)
            self.assertEqual(result['action'], 'REVIEW')
            self.assertIsNone(result['proposal'])
