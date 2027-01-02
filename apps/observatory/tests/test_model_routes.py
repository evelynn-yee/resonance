"""No live servers, credentials or environment inherited for routed requests."""
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import httpx

from observatory import diagnostics, hybrid, incremental, llama, memory_models as mm, memory_worker as cli, memory_store as ms
from observatory.model_routes import AREAS, Routes, Role, LOCAL, validate_origin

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
            brain = cli.routed_models(routes, policy=incremental.Policy(max_calls=64))
            roles = dict(interpretation=brain.role, classification=brain.classifier, salience=brain.scorer,
                         fit_review=brain.fit_reviewer, organization=brain.organizer, reflection=brain.reflector,
                         evidence_review=brain.reviewer, consolidation=brain.consolidator,
                         authored_comparison=brain.authored_comparator)
            self.assertEqual(set(roles) | {'embedding'}, set(AREAS))
            calls = []

            def fake(req, calls=calls):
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
            with patch.object(httpx,'Client',side_effect=lambda client=client, **kw: client(transport=httpx.MockTransport(fake), **kw)):
                embedder = routes.embedder('fixture/r1')
                self.addCleanup(embedder.client.close)
                self.assertEqual(embedder.embed(['synthetic']),[(.6,.8)])
                self.assertEqual(ms.revision(embedder), ('openai' if 'embedding' in remote else 'llama')+':fixture/r1')
                for role in roles.values():
                    self.assertEqual(brain._call(role, 'Test.', {}, mm._object(ok={'type':'boolean'})), {'ok':True})
            expected = []
            for area in ['embedding', *roles]:
                url = 'https://api.openai.com' if area in remote else LOCAL
                endpoint = 'embeddings' if area == 'embedding' else 'responses' if area in remote else 'chat/completions'
                expected.append((url+'/v1/'+endpoint, 'Bearer invented-'+area))
            self.assertEqual(calls, expected)
            self.assertNotIn('invented-', repr(vars(routes)))

    def test_pilot_counts_actual_transport_calls_and_reported_usage_only(self):
        pilot = diagnostics.Pilot(multiprocessing.get_context('fork'), ['worker'], {'PILOT_SPACE':'a'}, AREAS)
        self.enterContext(patch.object(diagnostics, 'pilot', pilot))
        routes = self.bindings(['classification'])
        brain = cli.routed_models(routes)
        schema = mm._object(ok={'type':'boolean'})
        def fake(req):
            if req.url.path == '/v1/embeddings':
                return httpx.Response(200, json=dict(model='fixture/shared', data=[dict(index=0,embedding=[3,4])],
                    usage=dict(prompt_tokens=9)))
            if req.url.path == '/v1/responses':
                return httpx.Response(200, json=dict(model='fixture/shared', status='completed',
                    output=[dict(type='message', role='assistant', content=[dict(type='output_text', text='{"ok":true}')])],
                    usage=dict(input_tokens=34, output_tokens=5)))
            if req.headers['authorization'].endswith('salience'):
                return httpx.Response(503)
            return httpx.Response(200, json=dict(model='fixture/shared',
                choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))],
                usage=dict(prompt_tokens=11, completion_tokens=7)))
        client = httpx.Client
        with patch.object(httpx,'Client',side_effect=lambda **kw: client(transport=httpx.MockTransport(fake), **kw)):
            model = routes.embedder('private-revision')
            with model.client:
                model.embed(['private phrase'])
            for role in (brain.role, brain.classifier):
                brain._call(role, 'private phrase', {}, schema)
            with self.assertRaises(llama.Failure):
                routes.generate(brain.scorer,brain.profile,'test',{},schema)
            with self.assertRaises(llama.Failure):
                routes.generate(brain.scorer,brain.profile,'x'*100000,{},schema)
        self.assertEqual(pilot.snapshot('a')['usage'], {
            'embedding': dict(calls=1, input=9, output=0, missing=0),
            'interpretation': dict(calls=1, input=11, output=7, missing=0),
            'classification': dict(calls=1, input=34, output=5, missing=0),
            'salience': dict(calls=1, input=0, output=0, missing=1)})
        pilot.record_usage('classification', {'input_tokens':True, 'output_tokens':-1})
        self.assertEqual(pilot.snapshot('a')['usage']['classification']['missing'], 1)
        self.assertEqual(pilot.snapshot('b')['usage'], {})
        self.assertNotIn('private', str(pilot.snapshot('a')))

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

    @unittest.skipUnless((APP/'deploy/set-model.sh').is_file(), 'host tool unavailable')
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

    def settings(self, area, **options):
        with (self.folder / ('model-' + area)).open('a') as file:
            file.write(json.dumps(options) + '\n')

    def test_generation_settings_apply_only_to_selected_role(self):
        self.bindings(['reflection', 'consolidation'])
        self.settings('reflection', tokens=4096, context=32768, temperature=.25, timeout=18,
                      top_p=.7, reasoning_effort='low', revision='nightly.2')
        self.settings('classification', tokens=128, context=2048, top_k=40, top_p=.9,
                      seed=0, temperature=1.2, timeout=7.5)
        brain = cli.routed_models(Routes(self.folder, allow_openai=True))
        for role, tokens, timeout, options in [
                (brain.reflector, 4096, 18, dict(temperature=.25, top_p=.7, reasoning={'effort':'low'})),
                (brain.consolidator, 2048, 60, {}),
                (brain.classifier, 128, 7.5, dict(temperature=1.2, top_p=.9, top_k=40, seed=0)),
                (brain.reviewer, 1024, 100, dict(temperature=0))]:
            with self.subTest(area=role.area), patch.object(llama, 'request_json') as post:
                if role.provider == 'openai':
                    post.return_value = dict(model=role.model, status='completed', output=[dict(
                        type='message', role='assistant', content=[dict(type='output_text',text='{"ok":true}')])])
                else:
                    post.return_value = dict(model=role.model, choices=[dict(finish_reason='stop',
                                             message=dict(content='{"ok":true}'))])
                brain._call(role, 'Test.', {}, mm._object(ok={'type':'boolean'}))
                url, headers, data, actual_timeout = post.call_args.args
                self.assertEqual(actual_timeout, timeout)
                self.assertEqual(headers, {'Authorization':'Bearer invented-'+role.area})
                self.assertEqual(data['max_output_tokens' if role.provider == 'openai' else 'max_tokens'], tokens)
                self.assertEqual({k:data[k] for k in ('temperature','top_p','top_k','seed','reasoning') if k in data},
                                 options)
                self.assertNotIn('nightly.2', str(data))
                self.assertNotIn('context', data)
                if role.provider == 'openai':
                    self.assertEqual(url, 'https://api.openai.com/v1/responses')
                    self.assertFalse(data['store'])
        self.assertFalse(brain.fits_episode([dict(human='x'*1000, assistant='')]))
        with patch.object(llama, 'request_json') as post, self.assertRaisesRegex(llama.Failure, 'context-budget'):
            brain._call(brain.classifier, 'Test.', {'item':'é'*850}, {})
        post.assert_not_called()
        items = [dict(id=i, value='x'*600) for i in range(1,6)]
        self.assertGreater(len(brain._groups(brain.classifier, {}, 'items', items, 'a', 'b')),1)
        self.assertEqual(len(brain._groups(brain.reflector, {}, 'items', items, 'a', 'b')),1)

    def test_reader_loads_only_one_binding_and_observes_both_budgets(self):
        for provider in ('llama','openai'):
            self.write('embedding', provider)
            self.settings('embedding', context=512, timeout=2.5)
            with patch('observatory.model_routes.os.open', wraps=os.open) as files:
                routes = Routes(self.folder, embedding_only=True, allow_openai=provider=='openai')
                self.assertEqual([call.args[0].name for call in files.call_args_list], ['model-embedding'])
            self.assertEqual(list(routes.roles), ['embedding'])
            with self.assertRaises(ValueError):
                cli.routed_models(routes)
            with self.assertRaises(ValueError):
                Routes(self.folder, embedding_only=True, allow_openai=True, reserved=['invented-embedding'])
            with self.assertRaises(ValueError):
                Routes(self.folder, allow_openai=True)
            client = httpx.Client
            calls = []
            def fake(req, calls=calls):
                calls.append((str(req.url), req.extensions['timeout']['read']))
                return httpx.Response(200,json=dict(model='fixture/shared',data=[dict(index=0,embedding=[3,4])]))
            with patch.object(httpx, 'Client', side_effect=lambda client=client, **kw: client(transport=httpx.MockTransport(fake), **kw)):
                model = routes.embedder('r2', budget_ms=45)
                self.addCleanup(model.client.close)
                self.assertEqual(model.budget,.045)
                self.assertEqual(model.embed(['é'*256]),[(.6,.8)])
                with self.assertRaises(ValueError):
                    model.embed(['é'*257])
                model.profile = model.profile.model_copy(update={'url':'https://unbound.invalid'})
                with self.assertRaises(ValueError):
                    model.embed(['synthetic'])
            origin = LOCAL if provider == 'llama' else 'https://api.openai.com'
            self.assertEqual(calls,[(origin+'/v1/embeddings',2.5)])
        with self.assertRaisesRegex(ValueError, 'not authorized'):
            Routes(self.folder, embedding_only=True)

    def test_reject_invalid_settings_and_redact_errors(self):
        self.bindings(())
        for area, provider, options in [
                ('embedding', 'llama', '{"tokens":128}'), ('embedding', 'openai', '{"temperature":0}'),
                ('salience', 'llama', '{"reasoning_effort":"high"}'), ('salience','openai','{"seed":0}'),
                ('salience','openai','{"origin_sha256":"x"}'),
                *(('salience','llama',raw) for raw in ('[]','null','{}\n{}','{"seed":null}',
                    '{"tokens":true}','{"temperature":NaN}','{"timeout":1e400}','{"context":512,"tokens":256}',
                    '{"context":131073}','{"tokens":16.0}','{"top_p":0}','{"timeout":0}',
                    '{"tokens":32,"tokens":128}','{"revision":" "}','{"url":"https://unbound.invalid"}',
                    '{"prompt":"private-injection"}','{"headers":{}}','{"padding":"'+'x'*4096+'"}'))]:
            path = self.write(area, provider)
            with path.open('a') as f:
                f.write(options+'\n')
            with self.subTest(area=area, options=options[:60]), self.assertRaisesRegex(ValueError, '^Check private model binding: '+area+'$'):
                Routes(self.folder, allow_openai=True)
            self.write(area, 'llama')

    def test_operator_origin_requires_explicit_key_binding(self):
        self.bindings(())
        for origin in ('http://192.0.2.1:9000', 'https://models.example', LOCAL):
            self.assertEqual(validate_origin(origin), origin)
        for origin in ('', None, 'https://api.openai.com', 'http://API.OPENAI.COM.', 'https://api.openai.com:443',
                       'https://host/', 'http://host/v1', 'http://a@host', 'http://a:b@host', 'http://a:0',
                       'http://a:65536', 'https://a?', 'https://a#', 'http://127.1', 'http://999.1.2.3',
                       'https://a\\@host', 'file://host', 'http://-host', 'https://ho\nst', 'http://a..b'):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                validate_origin(origin)
        with self.assertRaises(ValueError):
            Routes(self.folder, llama_origin='https://models.example')
        with self.assertRaises(ValueError):
            Routes(self.folder, llama_origin='https://models.example', embedding_only=True)
        brain = cli.routed_models(Routes(self.folder))
        brain.profile = brain.profile.model_copy(update=dict(url='https://unbound.invalid'))
        with patch.object(llama,'request_json') as post, self.assertRaisesRegex(ValueError, 'origin changed'):
            brain._call(brain.scorer, 'Test.', {}, mm._object(ok={'type':'boolean'}))
        post.assert_not_called()

    @unittest.skipUnless((APP/'deploy/set-model.sh').is_file(), 'host tool unavailable')
    def test_installer_validates_before_rotation_and_pins_explicit_origin(self):
        origin = 'https://models.example:8443'
        def install(area, provider, *opts, check=True):
            cmd = ['bash', str(APP/'deploy/set-model.sh'), str(self.folder), area, provider+'/fixture', *opts]
            result = subprocess.run(cmd, input='synthetic-'+area+'\n', text=True, capture_output=True,check=check)
            self.assertNotIn('synthetic-'+area, result.stdout+result.stderr)
            return result.returncode
        for area in AREAS:
            if area == 'reflection':
                install(area, 'openai', 'reasoning_effort=low', 'tokens=8192', 'context=32768')
                continue
            options = ['context=16384','timeout=9.2','origin='+origin]
            if area != 'embedding':
                options.extend(['tokens=256','temperature=0.5','top_p=0.9','top_k=42','seed=0','revision=weights-r2'])
            install(area,'llama',*options)
            self.assertNotIn(origin, (self.folder/('model-'+area)).read_text())
        for changed in (LOCAL, 'https://models.example', 'http://models.example:8443'):
            with self.assertRaises(ValueError):
                Routes(self.folder, llama_origin=changed, allow_openai=True)
        routes = Routes(self.folder, llama_origin=origin, allow_openai=True)
        reader = Routes(self.folder, llama_origin=origin, embedding_only=True)
        worker_model, reader_model = routes.embedder('rev'), reader.embedder('rev')
        for model in (worker_model,reader_model):
            self.addCleanup(model.client.close)
            self.assertEqual(model.profile.url, origin)
        self.assertEqual(worker_model.revision, reader_model.revision)
        self.assertNotEqual(worker_model.revision, 'llama:rev')
        brain = cli.routed_models(routes)
        self.assertEqual(brain.reflector.settings.reasoning_effort,'low')
        with patch.object(llama, 'request_json', side_effect=llama.Failure('http-500')) as post, self.assertRaises(llama.Failure):
            brain._call(brain.scorer, 'Test.', {}, mm._object(ok={'type':'boolean'}))
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.args[:2], (origin+'/v1/chat/completions',{'Authorization':'Bearer synthetic-salience'}))
        self.assertEqual(post.call_args.args[2]['max_tokens'],256)
        for area, provider, options in [('salience','llama',['timeout=1','timeout=2']),
                ('salience','llama',['tokens=512','context=768']), ('embedding','llama',['tokens=512']),
                ('salience','openai',['origin='+origin]), ('salience','llama',['origin=https://api.openai.com']),
                ('salience','llama',['url=https://a']), ('salience','llama',['top_p=1.1']),
                ('embedding','llama',['timeout=1e3']),('embedding','llama',['origin=http://a:65536']),
                ('salience','llama',['seed=2+3']),('salience','llama',['reasoning_effort=low'])]:
            path = self.folder/('model-'+area)
            before = path.read_bytes()
            with self.subTest(options=options):
                self.assertNotEqual(install(area,provider,*options,check=False),0)
                self.assertEqual(path.read_bytes(),before)

    def test_first_pass_cache_and_preflight_match_role_context(self):
        self.bindings(())
        policy = incremental.Policy('r1', 2, 1)
        items = [dict(id=i,value='x'*550) for i in range(1,10)]
        def first_pass():
            brain = cli.routed_models(Routes(self.folder),policy=policy)
            with brain.cycle('space'):
                brain.select('fern')
                key = brain._key('fern',brain.reflector,'Prompt',{'items':items},items)
                with patch.object(hybrid, 'passes', return_value=[({},'Final','Prompt')]), \
                        patch.object(brain, '_leaf', return_value=None) as leaf:
                    brain._reduce(brain.reflector,{},'items',items,'Final','Prompt',None)
                    decks = {('fern','person'):{i['id']:i for i in items}}
                    if leaf.call_count > 1:
                        with self.assertRaises(incremental.DreamBudgetExceeded):
                            brain.preflight(decks,lambda:None)
                    else:
                        brain.preflight(decks,lambda:None)
                    return key,leaf.call_count
        baseline = first_pass()
        self.assertEqual(baseline[1],0)
        self.settings('salience',context=3072,tokens=128)
        self.write('reflection','llama','rotated')
        self.assertEqual(first_pass(),baseline)
        self.settings('reflection',context=3072,tokens=128)
        smaller = first_pass()
        self.assertNotEqual(smaller[0],baseline[0])
        self.assertGreater(smaller[1],1)
        self.write('reflection','llama')
        self.settings('reflection',context=3072,tokens=128,revision='other-build')
        self.assertNotEqual(first_pass()[0],smaller[0])
