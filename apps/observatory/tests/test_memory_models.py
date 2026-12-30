import json
import os
import unittest
from unittest.mock import Mock, patch

from observatory import llama, memory_inference, memory_models
from observatory.fields import FIELDS


TEXT = 'I stopped entering contests after the judging rules changed.'
READINGS = ['The speaker stopped entering contests after a rule change.',
            'The speaker entered a contest with blind judging.',
            'The speaker still enters the annual team contest.']
PATTERN = 'The speaker may be selective about contests but still enters the annual team event.'
SCORE = dict(E=0, R=0, P=0, D=0, N=0, V=2, F=0, challenge=False, seed=False,
             uncertain=False, why='A change in participation.', fit='supported')
CHECK = dict(fit='supported', exceptions='preserved', salience='meaningful', caution='clear')


class ModelsTest(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='local-checker',
                                     prompt='Score source and fit.', output=memory_inference.JOINT)
        self.role = memory_inference.Interpreter(provider='openai', model='interpreter')
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN=self.profile.url, ENABLE_OPENAI=''))
        network = self.enterContext(patch.object(llama, 'request_json', side_effect=AssertionError))
        self.addCleanup(network.assert_not_called)
        self.sol = Mock()
        self.models = memory_models.Models(self.role, self.profile, generate=self.sol)

    def test_explicit_destinations_and_joint_schema(self):
        for profile in (self.profile, self.profile.model_copy(update={'url': 'http://elsewhere'}),
                        self.profile.model_copy(update={'output': llama.SCHEMA}),
                        self.profile.model_copy(update={'mode': 'gbnf'}),
                        self.profile.model_copy(update={'mapping': {'E': 'emotion'}})):
            with self.subTest(profile=profile.mode), self.assertRaises(ValueError):
                memory_models.Models(self.role, profile, generate=None if profile is self.profile else self.sol)
        with patch.dict(os.environ, LLAMA_ORIGIN=''), self.assertRaises(ValueError):
            memory_models.Models(self.role, self.profile, generate=self.sol)
        with self.assertRaises(ValueError):
            memory_models.Models('interpreter', self.profile, generate=self.sol)
        with patch.object(memory_inference, 'generate', return_value=json.dumps({'interpretation': READINGS[0]})) as gen:
            role = memory_inference.Interpreter(provider='llama', model='chosen')
            self.assertEqual(memory_models.Models(role, self.profile).interpret(TEXT, 'person'), READINGS[0])
            self.assertEqual(gen.call_args.args[0], role)

    def test_one_experience_with_direction_not_a_field_router(self):
        for direction, phrase, reading in [('person', 'third person', READINGS[0]),
                                           ('self', 'first person', 'I reconsidered competing.'),
                                           ('relationship', 'reciprocity', 'I felt uneasy judging their work.')]:
            text = TEXT if direction != 'relationship' else 'I felt uneasy judging their work.'
            self.sol.return_value = json.dumps(dict(interpretation=reading))
            self.assertEqual(self.models.interpret(text, direction), reading)
            role, prompt, data, schema = self.sol.call_args.args
            self.assertEqual((role, data), (self.role, {'memory': text}))
            self.assertIn(phrase, prompt)
            self.assertEqual(schema['required'], ['interpretation'])
            self.assertFalse(schema['additionalProperties'])

    def test_bad_input_never_sent(self):
        for text, direction in [(TEXT, 'soul'), (' ', 'person'), ('x' * 801, 'self'),
                                ('Observatory · generated context', 'relationship')]:
            with self.assertRaises(ValueError):
                self.models.interpret(text, direction)
        with self.assertRaises(ValueError):
            self.models.understand(READINGS, 'unknown')
        with self.assertRaises(ValueError):
            self.models.understand([READINGS[0], ''], 'self')
        self.sol.assert_not_called()

    def test_bad_reading_never_falls_back_to_raw(self):
        for raw in [None, '{}', '{"interpretation":"ok","interpretation":"again"}',
                    json.dumps(dict(interpretation='ok', extra=True)), ' ' * 4097 + '{}',
                    *(json.dumps(dict(interpretation=v)) for v in
                      [True, ' ', 'x' * 421, 'é' * 401, 'line\nbreak', 'Observatory · echo'])]:
            self.sol.return_value = raw
            with self.assertRaises(ValueError):
                self.models.interpret(TEXT, 'person')
        self.sol.side_effect = llama.Failure('timeout')
        with self.assertRaises(llama.Failure):
            self.models.interpret(TEXT, 'person')

    def test_joint_source_fit_and_policy_both_required(self):
        with patch.object(llama, 'generate') as local:
            for changes, action in [({}, 'keep'), (dict(V=0), 'skip'), (dict(N=3, V=0), 'review'),
                                    (dict(fit='unclear'), 'review'), (dict(fit='contradicted'), 'review'),
                                    (dict(seed=True), 'review'), (dict(challenge=True), 'review'),
                                    (dict(uncertain=True), 'review'), (dict(F=1), 'review')]:
                with self.subTest(changes=changes):
                    local.return_value = json.dumps(SCORE | changes)
                    self.assertEqual(self.models.assess(TEXT, READINGS[0]), action)
            profile, message = local.call_args.args
            self.assertIs(profile, self.profile)
            self.assertEqual(json.loads(message), dict(memory=TEXT, interpretation=READINGS[0]))
            for raw in [None, '{}', ' ' * 4097 + json.dumps(SCORE),
                        json.dumps(SCORE)[:-1] + ',"fit":"supported"}',
                        json.dumps({k: v for k, v in SCORE.items() if k != 'fit'}),
                        json.dumps(dict(SCORE, extra=True)), json.dumps(dict(SCORE, E=True)),
                        json.dumps(dict(SCORE, fit='invalid'))]:
                local.return_value = raw
                with self.assertRaises(ValueError):
                    self.models.assess(TEXT, READINGS[0])
            local.side_effect = llama.Failure('timeout')
            with self.assertRaises(llama.Failure):
                self.models.assess(TEXT, READINGS[0])
        self.sol.assert_not_called()

    def test_joint_score_uses_profile_threshold(self):
        profile = self.profile.model_copy(update={'threshold': 3})
        models = memory_models.Models(self.role, profile, generate=self.sol)
        with patch.object(llama, 'generate', return_value=json.dumps(SCORE)):
            result = models.assess(TEXT, READINGS[0])
        self.assertEqual(result, 'skip')
        self.assertEqual(result.detail, dict(fit='supported', rule='below-threshold', seed=False))

    def test_complete_pattern_or_abstain(self):
        self.assertIsNone(self.models.understand(READINGS[:1], 'person'))
        self.sol.assert_not_called()
        self.sol.return_value = json.dumps(dict(understanding=PATTERN))
        self.assertEqual(self.models.understand(READINGS, 'person'), PATTERN)
        role, prompt, payload, _ = self.sol.call_args.args
        self.assertEqual((role, payload), (self.role, dict(interpretations=READINGS)))
        self.assertIn('counterevidence', prompt)
        self.sol.return_value = json.dumps(dict(understanding=''))
        self.assertIsNone(self.models.understand(READINGS, 'person'))
        self.sol.return_value = json.dumps(dict(understanding='x' * 801))
        with self.assertRaises(ValueError):
            self.models.understand(READINGS, 'person')

    def test_separate_local_pattern_check(self):
        with patch.object(llama, 'generate') as local:
            for changes, action in [({}, 'keep'), (dict(salience='incidental'), 'skip'),
                                    (dict(salience='unclear'), 'review'), (dict(fit='unclear'), 'review'),
                                    (dict(fit='contradicted'), 'review'), (dict(caution='seed'), 'review'),
                                    (dict(caution='protected'), 'review'), (dict(exceptions='lost'), 'review'),
                                    (dict(exceptions='unclear'), 'review')]:
                with self.subTest(changes=changes):
                    local.return_value = json.dumps(CHECK | changes)
                    self.assertEqual(self.models.screen(READINGS, PATTERN), action)
            profile, message = local.call_args.args
            self.assertEqual((profile.url, profile.model), (self.profile.url, self.profile.model))
            self.assertEqual(json.loads(message), dict(interpretations=READINGS, understanding=PATTERN))
            self.assertNotEqual(profile.prompt, self.profile.prompt)
            self.assertEqual(set(profile.output['required']), set(CHECK))
            self.assertFalse(profile.output['additionalProperties'])
            self.assertEqual(self.profile.output, memory_inference.JOINT)
            for raw in ['{}', json.dumps(dict(CHECK, extra=False)), json.dumps(CHECK)[:-1] + ',"fit":"supported"}', ' ' * 4097 + json.dumps(CHECK)]:
                local.return_value = raw
                with self.assertRaises(ValueError):
                    self.models.screen(READINGS, PATTERN)
            local.side_effect = RuntimeError
            with self.assertRaises(RuntimeError):
                self.models.screen(READINGS, PATTERN)
        self.sol.assert_not_called()

    def test_no_clipping_to_fit_context(self):
        many = ['é' * 400] * 42
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            self.models.understand(many, 'person')
        self.sol.assert_not_called()
        with self.assertRaisesRegex(llama.Failure, 'context-budget'):
            self.models.screen(many, PATTERN)

    def test_card_is_only_a_projection_of_supplied_items(self):
        items = [dict(id=4, kind='interpretation', value=READINGS[2]),
                 dict(id=9, kind='understanding', value=PATTERN)]
        self.sol.return_value = json.dumps(dict(fields=[dict(field='observations', citations=[9, 4])]))
        self.assertEqual(self.models.dream('person', items), {'observations': (PATTERN + ' ' + READINGS[2], [9, 4])})
        for kind, phrase in [('person', 'third person'), ('soul', 'first person'), ('relationship', 'reciprocity')]:
            self.sol.return_value = '{"fields":[]}'
            self.assertEqual(self.models.dream(kind, items), {})
            _, prompt, payload, schema = self.sol.call_args.args
            self.assertIn(phrase, prompt)
            self.assertEqual(payload, dict(kind=kind, items=items))
            row = schema['properties']['fields']['items']['properties']
            self.assertEqual(row['field']['enum'], FIELDS[kind])
            self.assertEqual(row['citations']['items']['enum'], [4, 9])

    def test_no_card_feedback_or_ambiguous_input_ids(self):
        item = dict(id=1, kind='interpretation', value=READINGS[0])
        for items in [[item, item], [dict(item, kind='card')], [dict(item, id=True)],
                      [dict(item, observer='other')], [dict(item, value='Observatory · echo')]]:
            with self.assertRaises(ValueError):
                self.models.dream('person', items)
        with self.assertRaises(ValueError):
            self.models.dream('self', [item])
        self.assertEqual(self.models.dream('soul', []), {})
        self.sol.assert_not_called()

    def test_invalid_card_rejected_as_a_whole(self):
        items = [dict(id=i, kind='interpretation', value='x' * 400) for i in (1, 2)]
        row = dict(field='context', citations=[1])
        for rows in [[row, row], [row, dict(field='trust', citations=[1])], [dict(row, value='New claim')],
                     *([dict(row, citations=ids)] for ids in ([], [3], [True], [1.0], ['1'], [1, 1], [1, 2]))]:
            self.sol.return_value = json.dumps(dict(fields=rows))
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.models.dream('person', items)


class InterpreterTransport(unittest.TestCase):
    def setUp(self):
        self.local = 'http://llama.invalid:8080'
        self.enterContext(patch.dict(os.environ, clear=True, LLAMA_ORIGIN=self.local,
            LLAMA_KEY_ORIGIN=self.local, LLAMA_KEY='local-only', ENABLE_OPENAI='yes',
            OPENAI_API_KEY='cloud-only'))
        self.request = self.enterContext(patch.object(llama, 'request_json'))
        self.profile = llama.Profile(url=self.local, model='checker', output=memory_inference.JOINT)
        self.role = memory_inference.Interpreter(provider='openai', model='chosen')
        self.raw = json.dumps(dict(interpretation=READINGS[0]))

    def test_no_implicit_destination_or_runtime_fallback(self):
        for url in ['', 'https://api.openai.com', 'https://API.OPENAI.COM.:443',
                    'http://user@host', self.local + '/v1', self.local + '?query=yes']:
            with patch.dict(os.environ, LLAMA_ORIGIN=url):
                self.assertNotIn('llama', memory_inference.destinations())
        models = memory_models.Models(self.role, self.profile)
        for change in [dict(ENABLE_OPENAI='no'), dict(OPENAI_API_KEY=' ')]:
            with patch.dict(os.environ, change), self.assertRaisesRegex(llama.Failure, 'provider-disabled'):
                models.interpret(TEXT, 'person')
        self.request.assert_not_called()

    def test_each_interpreter_gets_only_its_own_key_and_the_one_experience(self):
        local = memory_inference.Interpreter(provider='llama', model='chosen')
        self.request.return_value = dict(model='chosen', choices=[dict(
            finish_reason='stop', message=dict(content=self.raw))])
        self.assertEqual(memory_models.Models(local, self.profile).interpret(TEXT, 'person'), READINGS[0])
        url, headers, body, _ = self.request.call_args.args
        self.assertEqual(url, self.local + '/v1/chat/completions')
        self.assertEqual(headers, {'Authorization': 'Bearer local-only'})
        self.assertEqual(json.loads(body['messages'][1]['content']), {'memory': TEXT})
        self.assertTrue(body['response_format']['json_schema']['strict'])
        self.request.return_value = dict(model='chosen-2025-01-01', status='completed', output=[dict(
            type='message', role='assistant', content=[dict(type='output_text', text=self.raw)])])
        self.assertEqual(memory_models.Models(self.role, self.profile).interpret(TEXT, 'person'), READINGS[0])
        url, headers, body, _ = self.request.call_args.args
        self.assertEqual(url, 'https://api.openai.com/v1/responses')
        self.assertEqual(headers, {'Authorization': 'Bearer cloud-only'})
        self.assertEqual(json.loads(body['input']), {'memory': TEXT})
        self.assertFalse(body['store'])
        self.assertTrue(body['text']['format']['strict'])
        self.assertEqual(body['text']['format']['schema'], memory_models.READING)

    def test_failed_or_unconfirmed_response_never_falls_back(self):
        models = memory_models.Models(self.role, self.profile)
        for reply in [dict(status='incomplete'), dict(status='completed', model='chosen-other'),
                      dict(status='completed', model='chosen', output=[dict(type='function_call')]),
                      llama.Failure('timeout')]:
            self.request.reset_mock()
            self.request.side_effect = [reply]
            with self.assertRaises(llama.Failure):
                models.interpret(TEXT, 'person')
            self.request.assert_called_once()


class Batches(unittest.TestCase):
    def test_every_interpretation_reaches_both_stages(self):
        values = [str(i)+'x'*490 for i in range(80)]
        obj = object.__new__(memory_models.Models)
        obj.profile = llama.Profile(url='http://localhost',model='small')
        obj._sol = Mock(return_value={'understanding':'a draft'})
        obj.screen = Mock(return_value='keep')
        self.assertEqual(obj.combine(values,'person'),'a draft')
        self.assertEqual([s for c in obj._sol.call_args_list for s in c.args[1]['interpretations']],values)
        self.assertEqual(obj.verify_all(values,'a draft'),'keep')
        self.assertEqual({s for c in obj.screen.call_args_list for s in c.args[0]},set(values))
