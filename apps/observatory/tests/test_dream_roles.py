"""Offline role separation. No real credentials or transport."""
import json
import unittest
from unittest.mock import Mock

from model_fixture import models
from observatory import hybrid, llama, memory_inference, memory_models as mm
from observatory.fields import FOUNDATIONS


class DreamRoutes(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='small')
        self.send = Mock()
        self.brain = models(self.profile, 'openai/medium', 'openai/large', generate=self.send)
        self.items = [dict(id=i, value=f'I walked in park {i}.', created='2026-01-01')
                      for i in range(1, mm.MAX_BATCH + 2)]

    def test_distinct_roles_cover_reduction_review_and_omissions(self):
        first = dict(citations=[1, 2], value='Two walks.')
        last = dict(citations=[len(self.items)], value='Another walk.')
        supported = dict(verdict='supported')
        self.send.side_effect = [json.dumps(response) for response in [
            dict(interpretation='I walked in park 1.'), dict(fit='supported', safe=True),
            dict(salience=25, redundant=False), first, last,
            dict(passages=[dict(value='I walked in parks.', citations=[1, 2])]),
            supported, supported, first, last, dict.fromkeys(FOUNDATIONS['soul']),
            dict(groups=[dict(title='Walks', members=[1])]), dict(selected=[1]),
            supported, supported]]
        source = 'Original report: walk in park 1.'
        reading = self.brain.interpret(source, 'self')
        self.assertEqual(self.brain.assess(source, reading), 'keep')
        self.assertEqual(self.brain.score(self.items[0], []), (25, False))
        deck = {i['id']: i for i in self.items}
        card = json.loads(hybrid.build(self.brain, 'soul', deck, {}, lambda: None))
        self.assertEqual(card['citations'], {'theme_01': [1, 2]})
        self.assertEqual([c.args[0].area for c in self.send.call_args_list], [
            'interpretation', 'fit_review', 'salience', 'reflection', 'reflection', 'reflection',
            'evidence_review', 'evidence_review', 'reflection', 'reflection', 'reflection',
            'organization', 'consolidation', 'evidence_review', 'evidence_review'])
        intake, assess, score, *dream = self.send.call_args_list
        self.assertEqual(intake.args[2], {'memory': source})
        self.assertEqual([c.args[0].model for c in [intake, assess, score]], ['medium', 'small', 'small'])
        for entry in dream:
            self.assertNotIn(source, str(entry.args))
            self.assertNotIn('2026-01-01', str(entry.args))
        for audit, omission in [dream[3:5], dream[-2:]]:
            self.assertEqual([i['id'] for i in audit.args[2]['items']], [1, 2])
            self.assertEqual([i['id'] for i in omission.args[2]['items']], list(range(3, len(deck) + 1)))
            self.assertIn(mm.CHECK_OMISSION, omission.args[1])

    def test_dream_only_provider_cannot_receive_intake_or_fall_back(self):
        brain = models(self.profile, 'llama/medium', 'openai/large', generate=self.send)
        self.send.side_effect = ['{"interpretation":"Park."}', TimeoutError]
        self.assertEqual(brain.interpret('Park.', 'self'), 'Park.')
        with self.assertRaises(TimeoutError):
            brain.draft('soul', self.items[:1])
        intake, dream = self.send.call_args_list
        self.assertEqual((intake.args[0].provider, dream.args[0].provider), ('llama', 'openai'))
        self.assertNotIn('Park.', str(dream.args[2]))

    def test_local_dream_is_explicit_even_when_intake_is_external(self):
        brain = models(self.profile, 'openai/medium', 'llama/large')
        brain.routes.callback = self.send
        self.send.return_value = '{"passages":null}'
        self.assertEqual(brain.draft('soul', self.items[:1])[0], [])
        self.send.assert_called_once()
        role = self.send.call_args.args[0]
        self.assertEqual((role.area, role.provider, role.model), ('reflection', 'llama', 'large'))

    def test_uncertain_episode_never_reroutes_to_interpreter(self):
        self.send.return_value = '{"decision":"uncertain"}'
        self.assertFalse(self.brain.continues([], {'human': 'A new question.'}, None))
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0].area, 'classification')

    def test_cache_identity_tracks_role_origin_and_limits(self):
        self.assertIsNone(mm.route_identity(object(), None))
        self.assertEqual(mm.route_identity(self.brain, self.brain.role),
                         ['interpretation', 'openai', 'medium', memory_inference.OPENAI,
                          self.brain.role.settings.model_dump()])
        scorer = mm.route_identity(self.brain, self.brain.scorer)
        self.assertEqual(scorer[:4], ['salience', 'llama', 'small', self.profile.url])
        self.assertNotEqual(scorer, mm.route_identity(self.brain, self.brain.classifier))
        for change in [dict(context=6000), dict(tokens=200), dict(timeout=5), dict(url='http://other')]:
            other = models(self.profile.model_copy(update=change))
            self.assertNotEqual(scorer, mm.route_identity(other, other.scorer))

    def test_separate_intake_check_cannot_override_guard_or_use_dream_role(self):
        self.send.side_effect = ['{"fit":"supported","safe":true}', '{"fit":"supported","safe":false}',
                                 '{"fit":"contradicted","safe":true}', '{"fit":"supported","safe":true}',
                                 TimeoutError]
        self.assertEqual(self.brain.assess('One book.', 'One book.'), 'keep')
        self.assertEqual(self.brain.assess('One book.', 'One book.'), 'review')
        self.assertEqual(self.brain.assess('One book.', 'Two books.'), 'review')
        self.assertEqual(self.brain.assess('One book.', '22 books.'), 'review')
        with self.assertRaises(TimeoutError):
            self.brain.assess('One book.', 'One book.')
        for c in self.send.call_args_list:
            self.assertEqual(c.args[0].area, 'fit_review')
            self.assertEqual(set(c.args[2]), {'memory', 'interpretation'})
            self.assertEqual(c.args[3], mm.CHECK)
