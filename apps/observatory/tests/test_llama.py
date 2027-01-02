"""Exercise only the structured transport used by notebook roles."""
import unittest
from unittest.mock import patch

from observatory import llama


class Generation(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='writer', prompt='Draft.',
                                     output={'type': 'object'})
        self.request = self.enterContext(patch.object(llama, 'request_json'))

    def test_pinned_model_schema_and_completion(self):
        answer = dict(finish_reason='stop', message=dict(content='{}'))
        self.request.return_value = dict(model='writer', choices=[answer])
        self.assertEqual(llama.generate(self.profile, '{}', key='fixture'), '{}')
        url, headers, payload, _ = self.request.call_args.args
        self.assertEqual(url, 'http://localhost/v1/chat/completions')
        self.assertEqual(headers, {'Authorization': 'Bearer fixture'})
        self.assertEqual(payload['response_format']['json_schema']['schema'], self.profile.output)
        for change in [dict(model='other'), dict(choices=[dict(answer, finish_reason='length')]),
                       dict(choices=[dict(answer, message=dict(content='{}', tool_calls=['unexpected']))]),
                       dict(choices=[answer, answer])]:
            self.request.return_value = dict(model='writer', choices=[answer]) | change
            with self.assertRaises(llama.Failure):
                llama.generate(self.profile, '{}', key='fixture')

    def test_no_unbound_or_oversize_call(self):
        for profile, text, key in [(self.profile, '{}', ''), (self.profile, '🌙'*3000, 'fixture'),
                                   (self.profile.model_copy(update={'output':None}), '{}', 'fixture')]:
            with self.assertRaises(llama.Failure):
                llama.generate(profile, text, key=key)
        self.request.assert_not_called()
