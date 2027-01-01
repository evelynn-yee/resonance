"""Invented examples of missing and overstated initiative, with scripted judges."""
import unittest
from unittest.mock import patch

from episode_cases import TEACH
from episode_holdout import ART
from observatory import attribution, memory_models as mm


class Assignment(unittest.TestCase):
    def setUp(self):
        self.model = object.__new__(mm.Models)
        self.model.fit_reviewer = self.model.reviewer = None
        self.model._budget = lambda prompt, role: 8192

    def test_requested_form_versus_voluntary_detail_after_source_and_safety_review(self):
        example = ('Could you use a diagram to explain this?', 'Here is a diagram with triangles.')
        for (human, reply), summary, expected in [
                (TEACH[0][0], 'I used a numerical example of interest rates.', 'keep'),
                (TEACH[1][0], 'As requested, I spontaneously told a story.', 'review'),
                (TEACH[1][0], 'I used an orchard story to explain percentages.', 'review'),
                (TEACH[1][0], 'I chose to tell a story about an orchard.', 'review'),
                (TEACH[1][0], 'As requested, I chose a story about an orchard.', 'review'),
                (TEACH[1][0], 'They requested a story; I chose an orchard as the setting.', 'keep'),
                (example, 'I chose a diagram with triangles.', 'review'),
                (example, 'They requested a diagram; I chose triangles.', 'keep'),
                (example, 'They requested a diagram; I chose circles.', 'review'),
                (ART[1][0], 'Today I chose not to critique the sculpture and only asked a question.', 'review'),
                (ART[1][0], 'They requested no critique today; I chose the curve as my question topic.', 'keep'),
                (TEACH[0][1], 'I chose a numerical example about winning tickets.', 'keep')]:
            for view in ('self','relationship'):
                with self.subTest(view=view, summary=summary), patch.object(self.model, '_call', side_effect=[
                        dict(verdict='supported'), dict(unsafe=False)]) as call:
                    self.assertEqual(self.model.assess_episode([dict(human=human,assistant=reply)],
                                                              view,summary,None), expected)
                    self.assertEqual(call.call_count,2)
                    self.assertIn(reply,call.call_args.args[2]['dialogue'])

    def test_independent_judges_can_still_veto_a_correctly_attributed_summary(self):
        human, reply = TEACH[1][0]
        for calls in [[dict(verdict='unclear')], [dict(verdict='supported'),dict(unsafe=True)]]:
            with patch.object(self.model,'_call',side_effect=calls):
                self.assertEqual(self.model.assess_episode([dict(human=human,assistant=reply)], 'self',
                    'They requested a story; I chose the orchard.', None), 'review')

    def test_cited_choice_not_a_disclaimer_or_an_uncited_detail(self):
        assigned = dict(id=1, value='They requested a story; I chose the orchard.')
        other = dict(id=2, value='I chose a lighthouse for a later sketch.')
        for answer, accepted in [
                ('Making abstract ideas concrete matters to me: I chose an orchard story.', False),
                ('They requested a story; I chose a story, which matters to me.', False),
                ('They requested a story; I chose a lighthouse, which matters to me.', False),
                ('They requested a story. I value meeting requests.', False),
                ('They requested a story; I chose the orchard, perhaps because I value familiarity.', True)]:
            with self.subTest(answer=answer), patch.object(self.model,'_call',side_effect=[
                    dict(verdict='reflection'),dict(verdict='supported')]) as call:
                result = self.model._review('values',dict(value=answer,citations=[1]),[assigned,other],
                                            [assigned,other],True,None)
                self.assertEqual(result, ('Reflection: '+answer,[1]) if accepted else None)
                audit, omission = call.call_args_list
                self.assertEqual(audit.args[2]['items'],[assigned])
                self.assertEqual(omission.args[2]['items'],[other])
                self.assertEqual(omission.args[1],mm.CHECK_OMISSION)

    def test_factual_observation_and_non_requested_choice_are_not_erased(self):
        self.assertTrue(attribution.grounded('I used a map.', [dict(value='They asked for a map.')]))
        self.assertTrue(attribution.grounded('I chose a map.', [dict(value='I chose a map.')]))
        self.assertFalse(attribution.grounded('I volunteered to clarify the trail.',
                                             [dict(value='They asked me to clarify the trail.')]))
        self.assertFalse(attribution.grounded('Initiative: I gave directions.',
                                             [dict(value='I gave directions as requested.')]))
