"""Offline notebook inference contracts. No model weights or server required."""
import json
import os
import unittest
from unittest.mock import Mock, patch

from observatory import llama, memory_inference, memory_models as mm
from observatory.fields import EVIDENCE, FIELDS


TEXT = 'I still enter the annual team contest, but not individual contests since 2024.'
READING = 'They stopped entering individual contests in 2024 but still enter the annual team contest.'
PATTERN = 'They may prefer competing as a team, though they once entered individual contests.'


def item(key, value=READING):
    return dict(id=key, value=value, created='2026-04-03T12:34:56.123456+00:00')


def gate_answer(schema):
    if 'evidence' not in schema['properties']:
        return '{"verdict":"supported"}'
    return ('{"evidence":true}' if schema['properties']['evidence']['type'] == 'boolean'
            else '{"evidence":"sufficient"}')


def reflection_input(items):
    return [dict(id=i['id'], value=i['value']) for i in items]


def note(value, *ids):
    return json.dumps(dict(value=value, citations=ids))


class ModelsTest(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='checker',
                                     prompt='A different private scoring rubric.', threshold=3)
        self.role = memory_inference.Interpreter(provider='llama', model='interpreter')
        self.enterContext(patch.dict(os.environ, clear=True, LLAMA_ORIGIN=self.profile.url,
                                    ENABLE_OPENAI='yes', OPENAI_API_KEY='unused'))
        self.network = self.enterContext(patch.object(llama, 'request_json', side_effect=AssertionError))
        self.generate = Mock()
        # Most fixtures isolate the paragraph writer. Script the two independent
        # checker responses separately so a note can never stand in for a verdict.
        self.gates = Mock(side_effect=gate_answer)
        def transport(role,prompt,payload,schema):
            if 'evidence' in schema['properties'] or 'verdict' in schema['properties']:
                return self.gates(schema)
            return self.generate(role,prompt,payload,schema)
        self.models = mm.Models(self.role, self.profile, generate=transport)

    def test_only_explicit_local_roles_even_with_injected_generator(self):
        for profile in (None, self.profile.model_copy(update={'url': 'http://elsewhere'}),
                        self.profile.model_copy(update={'mode': 'gbnf'}),
                        self.profile.model_copy(update={'mapping': {'E': 'emotion'}})):
            with self.assertRaises(ValueError):
                mm.Models(self.role, profile, generate=self.generate)
        for role in ('interpreter', self.role.model_copy(update={'provider': 'openai'})):
            with self.assertRaises(ValueError):
                mm.Models(role, self.profile, generate=self.generate)
        for url in ('', 'https://api.openai.com', 'http://elsewhere'):
            with patch.dict(os.environ, LLAMA_ORIGIN=url):
                with self.assertRaises(ValueError):
                    mm.Models(self.role, self.profile)
                with self.assertRaisesRegex(llama.Failure, 'provider-disabled'):
                    self.models.interpret(TEXT, 'person')
        self.generate.assert_not_called()
        self.network.assert_not_called()

    def test_local_roles_use_fixed_schemas_and_no_private_rubric(self):
        models = mm.Models(self.role, self.profile)
        with patch.object(llama, 'generate', side_effect=[json.dumps(dict(interpretation=READING)),
                          '{"fit":"supported","safe":true}', '{"salience":12,"redundant":false}',
                          '{"evidence":true}',note(PATTERN, 1),'{"verdict":"supported"}']) as local:
            models.interpret(TEXT, 'person')
            models.assess(TEXT, READING)
            models.score(item(1), [])
            models.reflect('person', 'preferences', [item(1)])
        profiles = [call.args[0] for call in local.call_args_list]
        self.assertEqual([p.model for p in profiles], ['interpreter', 'checker', 'checker', 'checker', 'interpreter','checker'])
        for p, fields in zip(profiles, [{'interpretation'}, {'fit', 'safe'}, {'salience', 'redundant'},
                                        {'evidence'}, {'value', 'citations'}, {'verdict'}], strict=True):
            self.assertEqual(p.url, self.profile.url)
            self.assertTrue(p.prompt.startswith(mm.COMMON))
            self.assertNotIn(self.profile.prompt, p.prompt)
            self.assertEqual(set(p.output['required']), fields)
            self.assertFalse(p.output['additionalProperties'])
        self.assertEqual(self.profile.output, llama.SCHEMA)

    def test_default_transport_no_external_fallback(self):
        models = mm.Models(self.role, self.profile)
        response = dict(choices=[dict(finish_reason='stop', message=dict(content=note(READING, 1)))])
        for answer in (llama.Failure('timeout'), dict(response, model='different')):
            self.network.reset_mock()
            self.network.side_effect = [answer]
            with self.assertRaises(llama.Failure):
                models.reflect('person', 'observations', [item(1)])
            self.network.assert_called_once()
            url, headers, body, _ = self.network.call_args.args
            self.assertEqual((url, headers), (self.profile.url + '/v1/chat/completions', {}))
            self.assertTrue(body['response_format']['json_schema']['strict'])
            self.assertEqual(body['model'], 'checker')

    def test_interpret_has_one_report_and_preserves_direction(self):
        for view, phrase in [('person', 'third person'), ('self', 'first person'),
                             ('relationship', 'reciprocity')]:
            self.generate.return_value = json.dumps(dict(interpretation=READING))
            self.assertEqual(self.models.interpret(TEXT, view), READING)
            role, prompt, data, schema = self.generate.call_args.args
            self.assertEqual((role, data, schema), (self.role, {'memory': TEXT}, mm.READING))
            for part in (phrase, 'concrete', 'quantities', 'Do not invent motives'):
                self.assertIn(part, prompt)

    def test_bad_input_never_sent(self):
        for text, view in [(TEXT, 'soul'), (' ', 'person'), ('x' * 801, 'self'),
                           ('Observatory · generated context', 'relationship')]:
            with self.assertRaises(ValueError):
                self.models.interpret(text, view)
        with self.assertRaises(ValueError):
            self.models.assess(TEXT, 'first\nsecond')
        for kind, field in [('self', 'values'), ('soul', 'aliases'), ('person', 'trust'),
                            ('relationship', None), ([], 'identity')]:
            with self.assertRaises(ValueError):
                self.models.reflect(kind, field, [item(1)])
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
                self.models.reflect('person', 'context', [*first, bad])
            with self.assertRaises(ValueError):
                self.models.score(first[0], [*first[1:], bad])
        with self.assertRaises(ValueError):
            self.models.score(item(1), None)
        with self.assertRaises(ValueError):
            self.models.reflect('person', 'context', {})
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

    def test_novel_paragraph_or_unknown_one_field_at_a_time(self):
        items = [item(4), item(8, 'They said they enjoy coordinating with teammates.')]
        self.assertIsNone(self.models.reflect('soul', 'values', []))
        self.generate.assert_not_called()
        self.generate.return_value = note(PATTERN, 8, 4)
        self.assertEqual(self.models.reflect('person', 'preferences', items), (PATTERN, [8, 4]))
        self.assertNotIn(PATTERN, [i['value'] for i in items])
        for kind, phrase in [('person', 'third person'), ('soul', 'first person'),
                             ('relationship', 'reciprocity')]:
            for field in FIELDS[kind]:
                self.generate.return_value = note(None)
                self.assertIsNone(self.models.reflect(kind, field, items))
                _, prompt, data, schema = self.generate.call_args.args
                self.assertIn(phrase, prompt)
                self.assertIn(mm.INSIGHT if field in mm.REFLECTIVE.get(kind, ()) else mm.REFLECT, prompt)
                self.assertEqual(data, dict(kind=kind, field=field, items=reflection_input(items)))
                self.assertEqual(schema['properties']['citations']['items']['enum'], [4, 8])

    def test_only_factual_fields_require_prior_evidence_screen(self):
        self.assertLessEqual(set(EVIDENCE), {field for fields in FIELDS.values() for field in fields})
        for kind, fields in FIELDS.items():
            for field in fields:
                with self.subTest(kind=kind, field=field):
                    send = Mock(side_effect=lambda role, prompt, data, schema:
                                gate_answer(schema) if 'evidence' in schema['properties'] else note(None))
                    models = mm.Models(self.role, self.profile, generate=send)
                    self.assertIsNone(models.reflect(kind, field, [item(1)]))
                    if field in mm.REFLECTIVE.get(kind, ()):
                        writer, = send.call_args_list
                        self.assertIn(mm.INSIGHT, writer.args[1])
                    else:
                        gate, writer = send.call_args_list
                        self.assertIn(mm.QUESTIONS[field], gate.args[1])
                        self.assertIn(EVIDENCE.get(field, mm.STRICT_TEST), gate.args[1])
                        self.assertEqual(gate.args[2], writer.args[2])
                    self.assertIn(mm.QUESTIONS[field], writer.args[1])
                    self.assertEqual(list(writer.args[3]['properties']), ['value', 'citations'])
                    self.assertEqual(writer.args[3]['required'], ['value', 'citations'])
        # The decoding hint does not alter the schema for transient notes.
        self.assertEqual(mm._cited([1])['required'], ['citations', 'value'])

    def test_both_sides_may_support_uncertainty_and_compatible_evidence_need_not_veto(self):
        readings = [item(1, 'I remember a red door.'), item(2, 'I remember a blue door.'),
                    item(3, 'The door had a handle.')]
        text = 'I remember the door as both red and blue; I am not sure which is right.'
        send = Mock(side_effect=['{"evidence":true}', note(text, 1, 2),
                                 '{"verdict":"supported"}', '{"verdict":"supported"}'])
        models = mm.Models(self.role, self.profile, generate=send)
        self.assertEqual(models.reflect('soul', 'uncertainties', readings), (text, [1, 2]))
        audit, omissions = send.call_args_list[-2:]
        self.assertIn(mm.VERIFY_FIELD, audit.args[1])
        self.assertEqual(audit.args[2]['items'], reflection_input(readings[:2]))
        self.assertIn(mm.CHECK_OMISSION, omissions.args[1])
        self.assertEqual(omissions.args[2]['items'], reflection_input(readings[2:]))

    def test_uncited_exception_cannot_rescue_a_failed_source_audit(self):
        readings = [item(1, 'I drew the first route.'), item(2, 'I drew the second route.'),
                    item(3, 'I walked the last one instead.')]
        send = Mock(side_effect=[note('I drew routes but walked one instead.', 1, 2),
                                 '{"events":"multiple"}',
                                 '{"verdict":"unsupported"}'])
        models = mm.Models(self.role, self.profile, generate=send)
        self.assertIsNone(models.reflect('soul', 'observed_patterns', readings))
        self.assertEqual(send.call_count, 3)
        self.assertEqual(send.call_args.args[2]['items'], reflection_input(readings[:2]))

    def test_evidence_and_claim_checks_abstain_without_rewriting(self):
        self.gates.side_effect = ['{"evidence":"insufficient"}', '{"verdict":"unsupported"}',
                                  '{"evidence":true}', '{}']
        self.assertIsNone(self.models.reflect('person','values',[item(3)]))
        self.generate.assert_not_called()
        self.generate.return_value = note('I aspire to compete.',3)
        self.assertIsNone(self.models.reflect('soul','aspirations',[item(3)]))
        self.generate.return_value = note('They entered 45 races.',3)
        self.assertIsNone(self.models.reflect('person','observations',[item(3)]))
        self.generate.return_value = note('I compete.',3)
        with self.assertRaises(ValueError):
            self.models.reflect('soul','identity',[item(3)])
        self.generate.return_value = '{"fit":"supported","safe":true}'
        self.assertEqual(self.models.assess('I chose an equation.', 'I chose 3/4 of 20.'),'review')

    def test_present_reflection_needs_citations_not_a_past_quotation(self):
        for kind,field in [('soul','likes'),('soul','dislikes'),('relationship','admiration')]:
            text = 'Looking back, I appreciate the attention to detail.'
            send = Mock(side_effect=[note(text, 2), '{"verdict":"reflection"}'])
            models = mm.Models(self.role,self.profile,generate=send)
            readings = [item(2,'They pointed out a duplicate and I corrected it.')]
            self.assertEqual(models.reflect(kind,field,readings), ('Reflection: '+text,[2]))
            draft, audit = send.call_args_list
            self.assertIn(mm.INSIGHT,draft.args[1])
            self.assertIn(mm.VERIFY_INSIGHT,audit.args[1])
            self.assertEqual(audit.args[2]['items'],reflection_input(readings))
            self.assertNotIn('Reflection:',audit.args[2]['answer'])

    def test_label_respects_card_limit_without_clipping(self):
        size = 400 - len(mm.REFLECTION_LABEL)
        for length in (size, size + 1):
            self.generate.return_value = note('x' * length,1)
            self.gates.side_effect = ['{"verdict":"reflection"}']
            if length == size:
                text, refs = self.models.reflect('soul','likes',[item(1)])
                self.assertEqual(len(text),400)
                self.assertEqual(refs,[1])
            else:
                with self.assertRaisesRegex(ValueError,'too long'):
                    self.models.reflect('soul','likes',[item(1)])

    def test_unsupported_past_and_direct_testimony(self):
        self.gates.side_effect = ['{"verdict":"unsupported"}', '{"verdict":"supported"}']
        self.generate.return_value = note('I enjoyed that story.',3)
        self.assertIsNone(self.models.reflect('soul','likes',[item(3,'I chose a story.')]))
        self.assertEqual(self.models.reflect('soul','likes',[item(3,'I enjoyed that story.')]),
                         ('I enjoyed that story.',[3]))

    def test_reflection_verdict_cannot_override_facts_or_permissions(self):
        for kind,field in [('person','values'),('relationship','boundaries'),('soul','designed_role')]:
            gate = '{"evidence":true}' if field in EVIDENCE else '{"evidence":"sufficient"}'
            send = Mock(side_effect=[gate, note('I may edit it.',1), '{"verdict":"reflection"}'])
            models = mm.Models(self.role,self.profile,generate=send)
            with self.assertRaisesRegex(ValueError,'response shape'):
                models.reflect(kind,field,[item(1,'No more edits.')])
            self.assertIn(mm.VERIFY_FIELD,send.call_args.args[1])

    def test_uncited_source_can_veto_but_never_substantiate(self):
        decisions = iter([note('I always use clay.',1),'{"events":"single"}',
                          '{"verdict":"supported"}','{"verdict":"unsupported"}'])
        send = Mock(side_effect=lambda *args:next(decisions))
        models = mm.Models(self.role,self.profile,generate=send)
        first,other = item(1,'I used clay.'),item(2,'I tried metal instead.')
        self.assertIsNone(models.reflect('soul','observed_patterns',[first,other]))
        self.assertEqual(send.call_args_list[2].args[2]['items'],reflection_input([first]))
        self.assertEqual(send.call_args_list[3].args[2]['items'],reflection_input([other]))

    def test_count_informs_review_without_vetoing_a_single_episode(self):
        readings = [item(1,'I wore a hat.'), item(2,'That same time I wore a hat.')]
        for events, verdict, claim in [('single','unsupported','I wore hats repeatedly.'),
                                       ('single','reflection','I wonder if I lean toward hats.'),
                                       ('multiple','supported','I wore hats repeatedly.')]:
            if events == 'multiple':
                readings[1] = item(2,'I wore a hat on a separate trip.')
            send = Mock(side_effect=[note(claim,1,2), json.dumps(dict(events=events)),
                                     json.dumps(dict(verdict=verdict))])
            models = mm.Models(self.role,self.profile,generate=send)
            result = models.reflect('soul','observed_patterns',readings)
            expected = ('Reflection: ' if verdict=='reflection' else '') + claim
            self.assertEqual(result, None if verdict=='unsupported' else (expected,[1,2]))
            draft, count, review = send.call_args_list
            self.assertIn(mm.PATTERN,draft.args[1])
            self.assertIn(mm.OCCASIONS,count.args[1])
            self.assertEqual(count.args[2],dict(items=reflection_input(readings)))
            self.assertEqual(review.args[2]['events'],events)

    def test_invalid_field_is_not_an_abstention(self):
        items = [item(1), item(2)]
        for raw in ['{}', '{"value":null}', '{"value":null,"citations":[],"claim":""}',
                    note(None, 1), note(PATTERN), note('', 1), note('  ', 1), note('é' * 401, 1),
                    note('one\ntwo', 1), note('A\u2029B', 1), note('Observatory · echo', 1),
                    *(note(PATTERN, *refs) for refs in ([True], [1.0], ['1'], [1, 1], [3]))]:
            self.generate.return_value = raw
            with self.assertRaises(ValueError):
                self.models.reflect('person', 'preferences', items)
        self.generate.return_value = note('é' * 400, 2)
        self.assertEqual(self.models.reflect('person', 'preferences', items), ('é' * 400, [2]))

    def test_multiple_levels_carry_original_refs_including_last_exception(self):
        last = mm.MAX_BATCH ** 2 + 1
        items = [item(i, 'They entered the team contest.') for i in range(1, last)]
        items.append(item(last, 'They declined the team contest this year.'))
        seen, levels, calls = [], [], []

        def scripted(role, prompt, data, schema):
            self.assertEqual(calls.pop(), 'checked')
            self.assertEqual((data['kind'], data['field']), ('person', 'observations'))
            ids = schema['properties']['citations']['items']['enum']
            if 'items' in data:
                seen.extend(data['items'])
                self.assertLessEqual(len(data['items']), mm.MAX_BATCH)
                self.assertEqual(ids, [i['id'] for i in data['items']])
            else:
                self.assertEqual(ids, [i for n in data['notes'] for i in n['citations']])
                levels.append(len(data['notes']))
            if mm.REFLECT in prompt:
                self.assertIn('declined', data['notes'][-1]['value'])
            return note('They usually enter but declined this year.' if last in ids else 'They entered.',
                        *dict.fromkeys([ids[0], ids[-1]]))

        self.generate.side_effect = scripted
        self.gates.side_effect = lambda schema: (calls.pop(), '{"evidence":true}' if 'evidence' in schema['properties'] else '{"verdict":"supported"}')[1]
        result = self.models.reflect('person', 'observations', items, checkpoint=lambda: calls.append('checked'))
        self.assertEqual(result, ('They usually enter but declined this year.', [1, last]))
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
            return '{"salience":74,"redundant":false}'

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
                        [note('First.', 1), note('Last.', last), note('Missing from notes.', 2)]):
            self.generate.side_effect = replies
            with self.assertRaises(ValueError):
                self.models.reflect('person', 'context', items)
        self.generate.side_effect = [note('Self-reference.', 100)]
        with self.assertRaises(ValueError):
            self.models.score(item(100), items)
        self.generate.side_effect = [note(None), note('Last.', last), note('Only the last.', last)]
        self.assertEqual(self.models.reflect('person', 'context', items), ('Only the last.', [last]))
        self.generate.side_effect = [note(None), note(None)]
        self.assertIsNone(self.models.reflect('person', 'context', items))

    def test_cancel_between_batches_and_before_final_inference(self):
        items = [item(i, 'An entry.') for i in range(1, mm.MAX_BATCH + 2)]
        for stop in (1, 2, 3):
            for attempt in (lambda check: self.models.reflect('person', 'context', items, checkpoint=check),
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
                self.models.reflect('person', 'context', items)
        self.assertEqual(self.generate.call_count, 3)

    def test_context_failure_never_clips_or_loops_on_singletons(self):
        small = self.profile.model_copy(update={'context': 512})
        models = mm.Models(self.role, small, generate=self.generate)
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            models.score(item(1), [])
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            models.reflect('person', 'context', [item(1)])
        models = mm.Models(self.role, self.profile.model_copy(update={'context': 3400}), generate=self.generate)
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            models.reflect('person', 'context', [item(i, 'é' * 400) for i in range(1, 4)])
        self.generate.assert_not_called()
