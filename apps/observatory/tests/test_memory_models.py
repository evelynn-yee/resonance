"""Offline notebook inference contracts. No model weights or server required."""
import json
import unittest
from unittest.mock import Mock, patch

from model_fixture import models
from observatory import hybrid, llama, memory_models as mm
from observatory.fields import FOUNDATIONS


TEXT = 'I still enter the annual team contest, but not individual contests since 2024.'
READING = 'They stopped entering individual contests in 2024 but still enter the annual team contest.'
PATTERN = 'They may prefer competing as a team, though they once entered individual contests.'


def item(key, value=READING):
    return dict(id=key, value=value, created='2026-04-03T12:34:56.123456+00:00')


def reflection_input(items):
    return [dict(id=i['id'], value=i['value']) for i in items]


def note(value, *ids):
    return json.dumps(dict(value=value, citations=ids))


def draft(value, *ids):
    return json.dumps(dict(passages=[dict(value=value, citations=ids)]))


class ModelsTest(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='checker')
        self.generate = Mock()
        self.models = models(self.profile, 'llama/interpreter', generate=self.generate)

    def test_only_configured_generation_roles_and_origin(self):
        routes = self.models.routes
        for profile in (None, self.profile.model_copy(update={'url': 'http://elsewhere'})):
            with self.assertRaises(ValueError):
                mm.Models(self.models.role, profile, routes=routes)
        with self.assertRaises(ValueError):
            mm.Models(self.models.scorer, self.profile, routes=routes)
        for role in ('interpreter', routes.roles['embedding'],
                     self.models.role.model_copy(update={'provider': 'openai'})):
            with self.assertRaises(ValueError):
                mm.Models(role, self.profile, routes=routes)
            with self.assertRaises(ValueError):
                self.models._call(role, mm.INTERPRET, {}, mm.READING)
        self.generate.assert_not_called()

    def test_fixed_schemas_and_roles(self):
        self.generate.side_effect = [json.dumps(dict(interpretation=READING)),
                                     '{"fit":"supported","safe":true}',
                                     '{"salience":12,"redundant":false}', '{"passages":null}']
        self.models.interpret(TEXT, 'person')
        self.models.assess(TEXT, READING)
        self.models.score(item(1), [])
        self.models.draft('soul', [item(1)])
        expected = [('interpretation', {'interpretation'}), ('fit_review', {'fit', 'safe'}),
                    ('salience', {'salience', 'redundant'}), ('reflection', {'passages'})]
        for call, (area, fields) in zip(self.generate.call_args_list, expected, strict=True):
            role, prompt, _, schema = call.args
            self.assertEqual(role.area, area)
            self.assertTrue(prompt.startswith(mm.COMMON))
            self.assertEqual(set(schema['required']), fields)
            self.assertFalse(schema['additionalProperties'])

    def test_interpret_has_one_report_and_preserves_direction(self):
        for view, phrase in [('person', 'third person'), ('self', 'first person'),
                             ('relationship', 'reciprocity')]:
            self.generate.return_value = json.dumps(dict(interpretation=READING))
            self.assertEqual(self.models.interpret(TEXT, view), READING)
            role, prompt, data, schema = self.generate.call_args.args
            self.assertEqual((role, data, schema), (self.models.role, {'memory': TEXT}, mm.READING))
            for part in (phrase, 'concrete', 'quantities', 'Do not invent motives'):
                self.assertIn(part, prompt)

    def test_bad_input_never_sent(self):
        for text, view in [(TEXT, 'soul'), (' ', 'person'), ('x' * 801, 'self'),
                           ('Observatory · generated context', 'relationship')]:
            with self.assertRaises(ValueError):
                self.models.interpret(text, view)
        with self.assertRaises(ValueError):
            self.models.assess(TEXT, 'first\nsecond')
        for kind in ('self', 'unknown', None):
            with self.assertRaises(ValueError):
                self.models.draft(kind, [item(1)])
        self.generate.assert_not_called()

    def test_bad_reading_never_falls_back_to_raw(self):
        for raw in [None, '{}', '{"interpretation":"ok","interpretation":"again"}',
                    json.dumps(dict(interpretation='ok', extra=True)), ' ' * 4097 + '{}',
                    *(json.dumps(dict(interpretation=v)) for v in
                      [True, ' ', 'x' * 421, 'é' * 401, 'line\nbreak', 'Observatory · echo'])]:
            self.generate.return_value = raw
            with self.assertRaises(ValueError):
                self.models.interpret(TEXT, 'person')
        self.generate.side_effect = llama.Failure('timeout')
        with self.assertRaises(llama.Failure):
            self.models.interpret(TEXT, 'person')

    def test_fit_and_safety_only_even_for_routine_detail(self):
        for fit in ('supported', 'unclear', 'contradicted'):
            for safe in (True, False):
                self.generate.return_value = json.dumps(dict(fit=fit, safe=safe))
                action = self.models.assess('Please sort these.', 'They asked for sorting.')
                self.assertIs(type(action), str)
                self.assertEqual(action, 'keep' if fit == 'supported' and safe else 'review')
        _, prompt, payload, _ = self.generate.call_args.args
        self.assertEqual(payload, {'memory': 'Please sort these.', 'interpretation': 'They asked for sorting.'})
        self.assertIn('Do not judge importance', prompt)
        for raw in ('{}', '{"fit":"supported","safe":1}', '{"fit":"other","safe":true}',
                    '{"fit":"supported","safe":false,"safe":true}',
                    '{"fit":"supported","safe":true,"salience":10}'):
            self.generate.return_value = raw
            with self.assertRaises(ValueError):
                self.models.assess(TEXT, READING)

    def test_no_card_or_ambiguous_inputs_even_in_last_batch(self):
        first = [item(i) for i in range(1, mm.MAX_BATCH + 1)]
        for bad in [None, {'id': 99, 'value': READING}, item(1), item(0), item(-1), item(True),
                    item(99.0), item(99, 'Observatory · echo'), item(99, 'é' * 401),
                    dict(item(99), created=None), dict(item(99), created='tomorrow'),
                    dict(item(99), kind='card'), dict(item(99), kind='understanding')]:
            with self.assertRaises(ValueError):
                self.models.draft('soul', [*first, bad])
            with self.assertRaises(ValueError):
                self.models.score(first[0], [*first[1:], bad])
        with self.assertRaises(ValueError):
            self.models.score(item(1), None)
        with self.assertRaises(ValueError):
            self.models.draft('soul', {})
        self.generate.assert_not_called()

    def test_salience_independent_of_redundancy(self):
        target, neighbours = item(1), [item(2)]
        checkpoint = Mock()
        for salience, redundant in ((0, False), (100, True), (87, False), (14, True)):
            self.generate.return_value = json.dumps(dict(salience=salience, redundant=redundant))
            self.assertEqual(self.models.score(target, neighbours, checkpoint=checkpoint), (salience, redundant))
            _, prompt, data, _ = self.generate.call_args.args
            self.assertEqual(data, dict(target=target, neighbours=neighbours))
            self.assertIn('counterevidence', prompt)
            self.assertIn('Independently', prompt)
        self.assertEqual(checkpoint.call_count, 4)
        self.generate.return_value = '{"salience":1,"redundant":false}'
        self.assertEqual(self.models.score(target, []), (1, False))
        self.generate.return_value = '{"salience":1,"redundant":true}'
        with self.assertRaises(ValueError):
            self.models.score(target, [])

    def test_malformed_score_is_not_a_low_score(self):
        for raw in [None, '{}', '{"salience":12,"redundant":1}', '{"salience":0,"redundant":false,"why":""}',
                    *(json.dumps(dict(salience=v, redundant=False)) for v in (-1, 101, 5.0, True, '10', None))]:
            self.generate.return_value = raw
            with self.assertRaises(ValueError):
                self.models.score(item(1), [item(2)])

    def foundation(self, kind, readings, *reviews, **answers):
        self.generate.reset_mock()
        self.generate.side_effect = [json.dumps(dict.fromkeys(FOUNDATIONS[kind]) | answers),
                                     *(json.dumps(r) for r in reviews)]
        return hybrid._foundation(self.models, kind, reflection_input(readings), readings, None)

    def test_foundation_questions_and_null_answers_share_one_pass(self):
        items = [item(4), item(8, 'They said they enjoy coordinating with teammates.')]
        self.assertEqual(self.models.draft('soul', []), ([], [], []))
        self.generate.assert_not_called()
        for kind, phrase in [('person', 'third person'), ('soul', 'first person'),
                             ('relationship', 'reciprocity')]:
            self.assertEqual(self.foundation(kind, items), (dict.fromkeys(FOUNDATIONS[kind]), {}))
            self.generate.assert_called_once()
            _, prompt, data, schema = self.generate.call_args.args
            self.assertIn(phrase, prompt)
            self.assertIn(hybrid.BASIC, prompt)
            questions = {key: hybrid.QUESTIONS[key] for key in FOUNDATIONS[kind]}
            self.assertEqual(data, dict(questions=questions, items=reflection_input(items)))
            self.assertEqual(schema['required'], list(questions))
            for field in schema['properties'].values():
                answer = field['anyOf'][1]
                self.assertEqual(answer['required'], ['value', 'citations'])
                self.assertEqual(answer['properties']['citations']['items']['enum'], [4, 8])
        self.assertEqual(mm._cited([1])['required'], ['citations', 'value'])

    def test_both_sides_may_support_uncertainty_and_compatible_evidence_need_not_veto(self):
        readings = [item(1, 'They remember a red door.'), item(2, 'They remember a blue door.'),
                    item(3, 'The door had a handle.')]
        text = 'They remember the door as both red and blue; the color is uncertain.'
        fields, refs = self.foundation('person', readings, dict(verdict='supported'), dict(verdict='supported'),
                                       context=dict(value=text, citations=[1, 2]))
        self.assertEqual((fields['context'], refs), (text, {'context': [1, 2]}))
        _, audit, omissions = self.generate.call_args_list
        self.assertIn(mm.VERIFY_FIELD, audit.args[1])
        self.assertEqual(audit.args[2]['items'], reflection_input(readings[:2]))
        self.assertIn(mm.CHECK_OMISSION, omissions.args[1])
        self.assertEqual(omissions.args[2]['items'], reflection_input(readings[2:]))

    def test_uncited_exception_cannot_rescue_a_failed_source_audit(self):
        readings = [item(1, 'I drew the first route.'), item(2, 'I drew the second route.'),
                    item(3, 'I walked the last one instead.')]
        answer = dict(value='I drew routes but walked one instead.', citations=[1, 2])
        fields, refs = self.foundation('soul', readings, dict(verdict='unsupported'), self_understanding=answer)
        self.assertIsNone(fields['self_understanding'])
        self.assertFalse(refs)
        self.assertEqual(self.generate.call_count, 2)
        self.assertEqual(self.generate.call_args.args[2]['items'], reflection_input(readings[:2]))

    def test_new_numbers_veto_claims_and_invalid_audits_are_not_abstentions(self):
        fields, refs = self.foundation('person', [item(3)], context=dict(value='They entered 45 races.', citations=[3]))
        self.assertIsNone(fields['context'])
        self.assertFalse(refs)
        self.generate.assert_called_once()
        with self.assertRaises(ValueError):
            self.foundation('person', [item(3)], {}, context=dict(value=READING, citations=[3]))
        self.generate.side_effect = ['{"fit":"supported","safe":true}']
        self.assertEqual(self.models.assess('I chose an equation.', 'I chose 3/4 of 20.'), 'review')

    def test_present_reflection_needs_citations_not_a_past_quotation(self):
        text = 'Looking back, I appreciate the attention to detail.'
        readings = [item(2, 'They pointed out a duplicate and I corrected it.')]
        for kind, field in [('soul', 'self_understanding'), ('relationship', 'understanding')]:
            fields, refs = self.foundation(kind, readings, dict(verdict='reflection'),
                                           **{field: dict(value=text, citations=[2])})
            self.assertEqual((fields[field], refs), ('Reflection: ' + text, {field: [2]}))
            _, audit = self.generate.call_args_list
            self.assertIn(mm.VERIFY_INSIGHT, audit.args[1])
            self.assertEqual(audit.args[2]['items'], reflection_input(readings))
            self.assertEqual(audit.args[2]['answer'], text)

    def test_reflection_verdict_cannot_override_facts_or_permissions(self):
        for kind, field in [('person', 'preferences'), ('relationship', 'boundaries'), ('soul', 'designed_role')]:
            with self.assertRaisesRegex(ValueError, 'response shape'):
                self.foundation(kind, [item(1, 'They mentioned an edit.')], dict(verdict='reflection'),
                                **{field: dict(value='They mentioned an edit.', citations=[1])})
            self.assertIn(mm.VERIFY_FIELD, self.generate.call_args.args[1])

    def test_invalid_foundation_is_not_an_abstention(self):
        items = [item(1), item(2)]
        for invalid in [{}, {'value': None}, dict(value=PATTERN, citations=[1], claim=''),
                        *(dict(value=v, citations=[1]) for v in
                          (None, '', '  ', 'x' * 360, 'one\ntwo', 'A\u2029B', 'Observatory · echo')),
                        *(dict(value=PATTERN, citations=refs) for refs in
                          ([], [True], [1.0], ['1'], [1, 1], [3]))]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.foundation('person', items, preferences=invalid)

    def test_multiple_levels_carry_original_refs_including_last_exception(self):
        last = mm.MAX_BATCH ** 2 + 1
        items = [item(i, 'They entered the team contest.') for i in range(1, last)]
        items.append(item(last, 'They declined the team contest this year.'))
        seen, levels, calls = [], [], []

        def scripted(role, prompt, data, schema):
            self.assertEqual(calls.pop(), 'checked')
            if 'passages' in schema['properties']:
                self.assertIn(mm.OPEN_DRAFT, prompt)
                self.assertIn('declined', data['notes'][-1]['value'])
                ids = [i for n in data['notes'] for i in n['citations']]
                self.assertEqual(ids[-1], last)
                levels.append(len(data['notes']))
                return draft('They usually enter but declined this year.', 1, last)
            self.assertIn(mm.OPEN_REDUCE, prompt)
            ids = schema['properties']['citations']['items']['enum']
            if 'items' in data:
                seen.extend(data['items'])
                self.assertLessEqual(len(data['items']), mm.MAX_BATCH)
                self.assertEqual(ids, [i['id'] for i in data['items']])
            else:
                self.assertEqual(ids, [i for n in data['notes'] for i in n['citations']])
                levels.append(len(data['notes']))
            return note('They usually enter but declined this year.' if last in ids else 'They entered.',
                        *dict.fromkeys([ids[0], ids[-1]]))

        self.generate.side_effect = scripted
        result, _, _ = self.models.draft('relationship', items, checkpoint=lambda: calls.append('checked'))
        self.assertEqual(result, [dict(value='They usually enter but declined this year.', citations=[1, last])])
        self.assertEqual(seen, reflection_input(items))
        self.assertGreaterEqual(len(levels), 3)  # two or more note batches, then the final call
        self.assertEqual(calls, [])

    def test_score_reduces_context_not_ratings_with_byte_budget(self):
        target = item(1, 'They returned this year.')
        neighbours = [item(i, 'é' * 400) for i in range(2, 42)]
        seen, calls = [], []

        def scripted(role, prompt, data, schema):
            self.assertEqual(calls.pop(), 'checked')
            self.assertEqual(data['target'], target)
            size = len(json.dumps(data, ensure_ascii=False).encode()) + len(prompt.encode())
            self.assertLessEqual(size + 256 + self.profile.tokens, self.profile.context)
            if 'neighbours' in data:
                seen.extend(data['neighbours'])
                self.assertNotIn('salience', schema['properties'])
                return note('An earlier entry.', data['neighbours'][0]['id'])
            self.assertIn('notes', data)
            self.assertEqual(schema, mm.RATING)
            # A reduction cannot certify that the nearest original alone is a duplicate.
            return '{"salience":74,"redundant":true}'

        self.generate.side_effect = scripted
        result = self.models.score(target, neighbours, checkpoint=lambda: calls.append('checked'))
        self.assertEqual(result, (74, False))
        self.assertEqual(seen, neighbours)
        self.assertGreater(self.generate.call_count, 3)
        self.assertEqual(calls, [])

    def test_no_cross_batch_citation_or_resurrection_after_reduction(self):
        items = [item(i, 'An entry.') for i in range(1, mm.MAX_BATCH + 2)]
        last = items[-1]['id']
        for replies in ([note('Outside batch.', last)],
                        [note('First.', 1), note('Last.', last), draft('Missing from notes.', 2)]):
            self.generate.side_effect = replies
            with self.assertRaises(ValueError):
                self.models.draft('soul', items)
        self.generate.side_effect = [note('Self-reference.', 100)]
        with self.assertRaises(ValueError):
            self.models.score(item(100), items)
        self.generate.side_effect = [note(None), note('Last.', last), draft('Only the last.', last)]
        self.assertEqual(self.models.draft('soul', items)[0], [dict(value='Only the last.', citations=[last])])
        self.generate.side_effect = [note(None), note(None)]
        self.assertEqual(self.models.draft('soul', items)[0], [])

    def test_cancel_between_batches_and_before_final_inference(self):
        items = [item(i, 'An entry.') for i in range(1, mm.MAX_BATCH + 2)]
        for stop in (1, 2, 3):
            for attempt in (lambda check: self.models.draft('soul', items, checkpoint=check),
                            lambda check: self.models.score(item(100), items, checkpoint=check)):
                check = Mock(side_effect=[None] * (stop - 1) + [RuntimeError('paused')])
                self.generate.reset_mock()
                self.generate.side_effect = [note('Entry.', 1), note('Entry.', items[-1]['id'])]
                with self.assertRaisesRegex(RuntimeError, 'paused'):
                    attempt(check)
                self.assertEqual(self.generate.call_count, stop - 1)

    def test_depth_bound_does_not_publish_a_partial_note(self):
        items = [item(i, 'An entry.') for i in range(1, 6)]
        self.generate.side_effect = [note('Entry.', key) for key in (1, 3, 5)]
        with patch.object(mm, 'MAX_BATCH', 2), patch.object(mm, 'MAX_REDUCTION_PASSES', 1):
            with self.assertRaisesRegex(llama.Failure, 'context-budget'):
                self.models.draft('soul', items)
        self.assertEqual(self.generate.call_count, 3)

    def test_context_failure_never_clips_or_loops_on_singletons(self):
        small = self.profile.model_copy(update={'context': 512, 'tokens': 64})
        model = models(small, generate=self.generate)
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            model.score(item(1), [])
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            model.draft('soul', [item(1)])
        model = models(self.profile.model_copy(update={'context': 3100}), generate=self.generate)
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            model.draft('soul', [item(i, 'é' * 400) for i in range(1, 4)])
        self.generate.assert_not_called()
