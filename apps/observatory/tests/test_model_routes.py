"""No live servers, credentials or environment inherited for routed requests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import httpx

from observatory import llama, memory_models as mm, memory_worker as cli, memory_store as ms
from observatory.model_routes import AREAS, Routes, Role, LOCAL

APP = Path(__file__).resolve().parents[1]


class ModelRoutes(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, dict(OPENAI_API_KEY='unused', LLAMA_KEY='unused',
                                                     LLAMA_KEY_ORIGIN=LOCAL, ENABLE_OPENAI='yes'), clear=True))

    def write(self, area, provider, key=None):
        path = self.folder / ('model-' + area)
        path.write_text(provider + '/fixture/shared\n' + (key or 'invented-' + area) + '\n')
        path.chmod(0o600)
        return path

    def bindings(self, remote):
        for area in AREAS:
            self.write(area, 'openai' if area in remote else 'llama')
        return Routes(self.folder, allow_openai=bool(remote))

    def test_same_model_independent_role_credentials_and_origins(self):
        for remote in ((), AREAS, AREAS[::2], AREAS[1::2]):
            routes = self.bindings(remote)
            brain = cli.routed_models(routes, reflection_limit=64)
            roles = dict(interpretation=brain.role, classification=brain.classifier, salience=brain.scorer,
                         fit_review=brain.fit_reviewer, organization=brain.organizer, reflection=brain.reflector,
                         evidence_review=brain.reviewer, consolidation=brain.consolidator,
                         authored_comparison=brain.authored_comparator)
            self.assertEqual(set(roles) | {'embedding'}, set(AREAS))
            calls = []

            def fake(req):
                data = json.loads(req.content)
                self.assertEqual(data['model'], 'fixture/shared')
                self.assertNotIn('invented-', req.content.decode())
                calls.append((str(req.url), req.headers['authorization']))
                if req.url.path == '/v1/embeddings':
                    result = dict(model=data['model'], data=[dict(index=0,embedding=[3,4])])
                elif req.url.path == '/v1/responses':
                    self.assertFalse(data['store'])
                    result = dict(model=data['model'], status='completed', output=[dict(type='message',
                                  role='assistant', content=[dict(type='output_text',text='{"ok":true}')])])
                else:
                    result = dict(model=data['model'], choices=[dict(finish_reason='stop',
                                  message=dict(content='{"ok":true}'))])
                return httpx.Response(200, json=result)

            client = httpx.Client
            with patch.object(httpx,'Client',side_effect=lambda **kw:client(transport=httpx.MockTransport(fake),**kw)):
                embedder = routes.embedder('fixture/r1')
                self.addCleanup(embedder.client.close)
                self.assertEqual(embedder.embed(['synthetic']),[(.6,.8)])
                self.assertEqual(ms.revision(embedder), ('openai' if 'embedding' in remote else 'llama')+':fixture/r1')
                for name, role in roles.items():
                    self.assertEqual(brain._call(role, 'Test.', {}, mm._object(ok={'type':'boolean'})), {'ok':True})
            expected = []
            for area in ['embedding', *roles]:
                url = 'https://api.openai.com' if area in remote else LOCAL
                endpoint = 'embeddings' if area == 'embedding' else 'responses' if area in remote else 'chat/completions'
                expected.append((url+'/v1/'+endpoint, 'Bearer invented-'+area))
            self.assertEqual(calls, expected)
            self.assertNotIn('invented-', repr(vars(routes)))

    def test_never_forward_after_failure_or_uncertainty(self):
        routes = self.bindings(['classification'])
        brain = cli.routed_models(routes)
        with patch.object(llama, 'request_json', side_effect=llama.Failure('http-401')) as post:
            with self.assertRaises(llama.Failure):
                brain.continues([], {}, lambda:None)
            self.assertEqual(post.call_count, 1)
        with patch.object(routes,'generate',return_value='{"decision":"uncertain"}') as send:
            self.assertFalse(brain.continues([], {}, lambda:None))
            self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_args.args[0].area,'classification')
        for role in (Role(area='salience', provider='openai', model='fixture/shared'),routes.roles['embedding']):
            with self.assertRaises(ValueError):
                brain._call(role, 'Test.', {}, {})

    def test_reject_unsafe_missing_and_unapproved(self):
        self.bindings(['reflection'])
        with self.assertRaisesRegex(ValueError, 'not authorized'):
            Routes(self.folder)
        with self.assertRaisesRegex(ValueError, 'reuse'):
            Routes(self.folder,allow_openai=True,reserved={'invented-reflection'})
        path = self.write('salience','llama','invented-reflection')
        with self.assertRaisesRegex(ValueError, 'reuse'):
            Routes(self.folder,allow_openai=True)
        for bad in ['unknown/model','llama/','openai','openai/../bad',' llama/name','openai/foo\ninline']:
            path.write_text(bad+'\nprivate-fixture\n')
            with self.assertRaises(ValueError) as exc:
                Routes(self.folder,allow_openai=True)
            self.assertNotIn('private-fixture',str(exc.exception))
        self.write('salience','llama').chmod(0o644)
        with self.assertRaises(ValueError):
            Routes(self.folder,allow_openai=True)
        path.unlink()
        with self.assertRaises(ValueError):
            Routes(self.folder,allow_openai=True)
        path.symlink_to(self.folder/'model-embedding')
        with self.assertRaises(ValueError):
            Routes(self.folder,allow_openai=True)

    @unittest.skipUnless((APP/'deploy/set-model.sh').is_file(), 'host tool not in scoring release')
    def test_private_prompt_rotation(self):
        self.bindings(())
        for area in AREAS:
            cmd = ['bash', str(APP/'deploy/set-model.sh'), str(self.folder), area, 'openai/new-model']
            result = subprocess.run(cmd, input='private-fixture\n', text=True, capture_output=True,check=True)
            self.assertNotIn('private-fixture', result.stdout+result.stderr)
            file = self.folder/('model-'+area)
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(file.read_text(), 'openai/new-model\nprivate-fixture\n')
        self.assertTrue(Routes(self.folder,allow_openai=True).external)
        self.assertNotEqual(subprocess.run(cmd,input='\n',text=True,capture_output=True).returncode,0)
        self.assertEqual(file.read_text(),'openai/new-model\nprivate-fixture\n')
