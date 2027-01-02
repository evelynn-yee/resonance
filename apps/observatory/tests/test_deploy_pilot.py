"""Run the real pilot processes on disposable Unix sockets; never use a live host."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import stat
import subprocess
import sys
import tempfile
import time
import unittest

from pilot_fixture import PilotIO, REVISION, save


APP = Path(__file__).resolve().parents[1]
# scripts/pilot-smoke uses isolated Python; import only this checkout's app and launcher.
sys.path.insert(0, str(APP))
PILOT = APP/'compose.pilot.yaml'
# Run the entry point with temporary mount equivalents. Deny TCP and DNS even
# if a regression attempts inference. Do not inherit the operator's environment.
CHILD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from observatory import _pilot as pilot

def offline(event, args):
    if event == 'socket.getaddrinfo' or (event in ('socket.bind','socket.connect') and
                                         args[0].family != pilot.socket.AF_UNIX):
        raise AssertionError('network access attempted')
sys.addaudithook(offline)
root = Path(sys.argv[1])
pilot.main(sys.argv[2:], app=root, run=root, config=root/'config', data=root/'data')
'''


def compose_cli(env):
    for cli in (['docker', 'compose'], ['docker-compose']):
        if shutil.which(cli[0]) and not subprocess.run(cli + ['version'], env=env, capture_output=True,
                                                      timeout=10).returncode:
            return cli
    raise unittest.SkipTest('Docker Compose plugin or standalone validator unavailable')


class Pilot(PilotIO, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pilot-')))
        self.prepare()

    def prepare(self):
        self.root = self.install('blue')
        self.env = dict(PILOT_REVISION=REVISION, PILOT_INSTANCE='stage', PILOT_READER='off',
                        PILOT_CAPTURE_SCOPE='off', PILOT_PROCESS='off', PILOT_EMBED_REVISION='fixture-1',
                        PILOT_REFLECTION_LIMIT='8',
                        OBSERVATORY_EMBED_URL='invalid-inherited-url', ENABLE_OPENAI='yes',
                        OPENAI_API_KEY='not-a-real-key', LLAMA_ORIGIN='https://invalid.example')

    def configure(self, *roles):
        self.env.update(PILOT_READER='on' if 'reader' in roles else 'off',
                        PILOT_CAPTURE_SCOPE='synthetic' if 'writer' in roles else 'off',
                        PILOT_PROCESS='roles' if 'worker' in roles else 'off')

    def command(self, *args):
        return [sys.executable, '-I', '-B', '-c', CHILD, str(self.root), *args]

    def healthy(self):
        return subprocess.run(self.command('check'), cwd=APP, env=self.env,
                              capture_output=True, timeout=16).returncode == 0

    def start(self, *roles):
        self.configure(*roles)
        if 'worker' in roles:
            self.env['PILOT_MODEL_NETWORK'] = 'internal'
        else:
            self.env.pop('PILOT_MODEL_NETWORK', None)
        return subprocess.Popen(self.command('run'), cwd=APP, env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

    def wait_ready(self, proc):
        deadline = time.monotonic()+25
        while True:
            if proc.poll() is not None:
                self.fail(f'Observatory exited: {proc.stderr.read()}')
            if self.path('web').is_socket() and self.healthy():
                break
            if time.monotonic() >= deadline:
                self.fail('Observatory not ready')
            time.sleep(.08)

    @contextmanager
    def service(self, *roles):
        with self.start(*roles) as proc:
            try:
                self.wait_ready(proc)
                for role in ('web','reader','writer'):
                    if role in roles:
                        self.assertEqual(stat.S_IMODE(self.path(role).stat().st_mode), 0o600)
                    else:
                        self.assertFalse(self.path(role).exists())
                yield proc
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                        self.fail('Observatory failed to stop gracefully')
            self.assertEqual(proc.returncode, 0, proc.stderr.read())
            for role in ('web','reader','writer'):
                self.assertFalse(self.path(role).exists())
            self.assertFalse(self.healthy())

    def test_read_capture_disable_and_switch_back(self):
        spaces = '/api/v1/spaces'
        sender = dict(harness='openclaw', instance='stage', kind='human', external_id='fern')
        pair = dict(observer=dict(sender, kind='agent', external_id='kite'), sender=sender)
        with self.service('web'):
            self.request('web', '/', status=401, key='reader')
            sid = self.request('web', spaces, dict(agent='kite'))['id']
            self.env['PILOT_SPACE'] = sid
            base = spaces+'/'+sid
            self.request('web', base+'/identities', dict(subject='fern', label='Fern', previous=0))
            for account in pair.values():
                self.request('web', base+'/links', dict(account=account, subject=account['external_id']))
            notebook = base+'/notebook'

            def telemetry():
                return self.request('web', notebook)['health']['pilot']

            self.assertEqual(set(telemetry()['services'].values()), {'off'})

            def control(action):
                gen = self.request('web', notebook)['controls']['generation']
                return self.request('web', notebook+'/controls', dict(action=action, generation=gen))

            def read(**kwargs):
                return self.request('reader', '/local/v1/linked', dict(pair, cue='Paper birds?'), **kwargs)

        with self.service('web','reader'):
            self.assertNotIn('binding', read())
            read(status=403, key='writer')
            self.assertEqual(telemetry()['reads']['lookups'], 1)
            self.assertEqual(telemetry()['reads']['hits'], 0)
            self.request('web', notebook+'/foundations', dict(subject='fern', kind='person', previous=0,
                         fields={'preferences':'Paper birds'}, themes=[]))
            self.assertTrue(read()['cards'])
            self.assertEqual(telemetry()['reads']['hits'], 1)
            self.assertNotIn('Paper birds', str(telemetry()))
        with self.service('web','reader','writer'):
            self.assertEqual(telemetry()['reads']['lookups'], 0)
            control('allow')
            report = dict(pair, text='Paper birds.', event='b'*64, binding=read()['binding'])
            observe = '/local/v1/observe'
            self.request('writer', observe, report, key='reader', status=403)
            self.assertIsNone(telemetry()['writer']['accepted'])
            self.assertEqual(self.request('writer', observe, report), {'accepted': True})
            self.assertIsNotNone(telemetry()['writer']['accepted'])
            self.assertFalse(self.request('writer', observe, dict(report, text='Changed.'))['accepted'])
            self.assertIsNotNone(telemetry()['writer']['declined'])
            self.assertNotIn(report['binding'], str(telemetry()))
            control('stop')
            self.assertNotIn('binding', read())
            self.request('writer', observe, dict(report, event='c'*64), status=403)
            control('hide')
            self.assertIsNone(read()['cards'])
            control('pause')
        with self.service('web','reader','writer','worker'):
            self.assertEqual(self.request('web', notebook)['events'], {'pending': 1})
            # The external health probe can win the race with the parent's
            # first lock check by one startup polling interval.
            deadline = time.monotonic()+5
            while 'starting' in telemetry()['services'].values() and time.monotonic()<deadline:
                time.sleep(.05)
            self.assertEqual(set(telemetry()['services'].values()), {'started'})
            self.assertIsNone(telemetry()['writer']['accepted'])
            self.assertFalse(telemetry()['usage'])
            self.request('writer', observe, dict(report, event='d'*64), status=403)
            self.assertIsNone(read()['cards'])
        blue = self.root
        self.root = self.install('green')
        with self.service('web'):
            self.assertEqual(self.request('web', spaces), [])
            self.request('web', spaces, dict(agent='owl'))
        self.root = blue
        with self.service('web'):
            self.assertEqual([s['id'] for s in self.request('web', spaces)], [sid])
            state = self.request('web', notebook)
            self.assertEqual(state['events'], {'pending': 1})
            receipts = self.request('web', notebook+'/records?view=events')['items']
            self.assertEqual([(r['event'], r['attempts']) for r in receipts], [('b'*64, 0)])
            self.assertTrue(state['controls']['paused'])
            self.assertFalse(state['controls']['capture'] or state['controls']['recall'])

    def test_legacy_git_hash_and_invalid_length(self):
        self.env['PILOT_REVISION'] = 'c'*40
        save(self.root/'REVISION', self.env['PILOT_REVISION'])
        with self.service('web'):
            self.assertEqual(self.request('web', '/api/v1/spaces'), [])
        self.env['PILOT_REVISION'] = 'a'*48
        save(self.root/'REVISION', self.env['PILOT_REVISION'])
        result = subprocess.run(self.command('run'), cwd=APP, env=self.env,
                                text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('revision mismatch', result.stderr)

    def refused(self, reason, **changes):
        result = subprocess.run(self.command('run'), cwd=APP, env=self.env | changes,
                                text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(reason, result.stderr)
        self.assertNotIn(self.token('web'), result.stderr)

    def test_semantic_matching_worker_opt_in(self):
        from observatory import _pilot as pilot
        keys = self.root/'keys'
        settings = self.env | dict(PILOT_PROCESS='roles',PILOT_SPACE='e'*32,PILOT_MODEL_NETWORK='internal')
        settings['PILOT_EMBED_REVISION'] = 'fixture/chunk-v1'
        self.assertNotIn('--semantic-themes',pilot.worker_config(settings,keys)[0])
        settings['PILOT_SEMANTIC_THEMES'] = 'on'
        self.assertIn('worker',pilot.enabled(settings))
        self.assertIn('--semantic-themes',pilot.worker_config(settings,keys)[0])

    def test_paused_remote_role_worker(self):
        from observatory.model_routes import AREAS
        with self.service('web'):
            sid = self.request('web','/api/v1/spaces',dict(agent='kite'))['id']
            notebook = '/api/v1/spaces/'+sid+'/notebook'
            gen = self.request('web',notebook)['controls']['generation']
            self.request('web',notebook+'/controls',dict(action='pause',generation=gen))
        keys = self.root/'keys'
        for area in AREAS:
            save(keys/('model-'+area), 'openai/fixture\ninvented-for-'+area)
        self.env.update(PILOT_SPACE=sid, PILOT_PROCESS='roles', PILOT_MODEL_NETWORK='external',
                        PILOT_ALLOW_OPENAI='yes')
        with subprocess.Popen(self.command('run'),cwd=APP,env=self.env,stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE,text=True) as proc:
            try:
                self.wait_ready(proc)
                self.assertTrue(self.request('web',notebook)['controls']['paused'])
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=15)
            self.assertEqual(proc.returncode,0,proc.stderr.read())

    def test_explicit_roles_and_credential_separation(self):
        from observatory import _pilot as pilot
        from observatory.model_routes import AREAS
        keys = self.root/'keys'
        for area in AREAS:
            save(keys/('model-'+area), 'llama/fixture\ninvented-for-'+area)
        settings = self.env | dict(PILOT_PROCESS='roles', PILOT_SPACE='e'*32, PILOT_MODEL_NETWORK='internal')

        def launch(spec):
            return pilot.plan(spec, pilot.enabled(spec), keys, self.root/'config', self.root/'data')

        local = launch(settings)
        self.assertNotIn('--allow-openai', local['worker'][1])
        self.assertNotIn('invented-for-',repr(local))
        save(keys/'model-reflection','openai/fixture\ninvented-for-reflection')
        with self.assertRaisesRegex(ValueError,'not authorized'):
            launch(settings)
        with self.assertRaisesRegex(ValueError,'explicit OpenAI'):
            launch(settings | dict(PILOT_ALLOW_OPENAI='yes'))
        external = settings | dict(PILOT_ALLOW_OPENAI='yes', PILOT_MODEL_NETWORK='external')
        jobs = launch(external)
        self.assertIn('--allow-openai',jobs['worker'][1])
        self.assertNotIn('invented-for-',repr(jobs))
        self.assertNotIn('LLAMA_KEY',jobs['worker'][0])
        self.assertNotIn('OPENAI_API_KEY',jobs['worker'][0])
        for name in ('web', 'reader', 'writer'):
            save(keys/'model-reflection','openai/fixture\n'+self.token(name))
            with self.assertRaisesRegex(ValueError,'reuse'):
                launch(external)

    def test_refuse_unapproved_launch(self):
        self.refused('revision mismatch', PILOT_REVISION='b'*40)
        self.refused('Invalid reader', PILOT_READER='true')
        self.refused('reader binding', PILOT_CAPTURE_SCOPE='synthetic')
        self.refused('Invalid capture scope', PILOT_CAPTURE_SCOPE='1')
        self.refused('Invalid processing', PILOT_PROCESS='yes')
        self.refused('Invalid processing', PILOT_PROCESS='local')
        self.refused('Semantic themes', PILOT_SEMANTIC_THEMES='on')
        self.refused('Semantic themes', PILOT_PROCESS='roles', PILOT_SEMANTIC_THEMES='yes')
        self.refused('Missing private model override', PILOT_PROCESS='roles')
        self.refused('one notebook ID', PILOT_READER='on', PILOT_CAPTURE_SCOPE='synthetic')
        self.env.update(PILOT_SPACE='e'*32, PILOT_MODEL_NETWORK='internal')
        keys = self.root/'keys'
        self.refused('call limit', PILOT_PROCESS='roles', PILOT_REFLECTION_LIMIT='0')
        self.refused('model binding', PILOT_PROCESS='roles', PILOT_LLAMA_ORIGIN='https://unbound.example')
        (keys/'model-classification').unlink()
        self.refused('model binding', PILOT_PROCESS='roles')
        save(self.root/'keys/reader',self.token('web'))
        self.refused('separate credentials', PILOT_READER='on')
        (self.root/'keys/web').chmod(0o644)
        self.refused('private mount ownership')
        self.assertFalse(self.path('web').exists())

    def test_web_only_needs_no_optional_credentials_and_rejects_second_supervisor(self):
        for key in (self.root/'keys').iterdir():
            if key.name != 'web':
                key.unlink()
        with self.service('web'):
            self.refused('BlockingIOError')
            self.assertEqual(self.request('web','/api/v1/spaces'), [])

    @unittest.skipUnless(hasattr(socket,'SO_PEERCRED'), 'Linux process test')
    def test_unexpected_child_exit_stops_siblings_and_allows_restart(self):
        with self.start('web','reader') as proc:
            try:
                self.wait_ready(proc)
                children = []
                for role in ('web','reader'):
                    with socket.socket(socket.AF_UNIX) as peer:
                        peer.connect(str(self.path(role)))
                        cred = peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12)
                        pid, uid, _ = struct.unpack('iII',cred)
                        self.assertEqual(uid,os.getuid())
                        self.assertGreater(pid,1)
                        children.append(pid)
                self.assertEqual(len(set(children)),2)
                os.kill(children[-1],signal.SIGKILL)
                self.assertNotEqual(proc.wait(timeout=15),0)
                self.assertIn('exited unexpectedly',proc.stderr.read())
                self.assertFalse(self.healthy())
                for pid in children:
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pid,0)
            finally:
                if proc.poll() is None:
                    proc.terminate()
        with self.service('web'):
            self.assertFalse(self.path('reader').exists())
        with self.service('web','reader'):
            self.assertEqual(self.request('web','/api/v1/spaces'), [])

    @unittest.skipUnless(PILOT.is_file(), 'local source Compose unavailable')
    def test_compose_config(self):
        env = dict(PATH=os.environ['PATH'], HOME=str(self.tmp), PILOT_ROOT=str(self.root),
                   PILOT_UID='1234', PILOT_GID='1234', PILOT_REVISION=REVISION)
        empty = self.tmp/'empty.env'
        empty.touch()
        cmd = compose_cli(env) + ['--env-file', str(empty), '-f', str(PILOT)]
        def render(*flags):
            return json.loads(subprocess.check_output(cmd+list(flags)+['config', '--format', 'json'],
                                                      env=env, timeout=20))
        cloud = render('-f',str(APP/'compose.pilot-openai.yaml'))
        svc = cloud['services']['observatory']
        self.assertEqual(svc['environment']['PILOT_ALLOW_OPENAI'], 'no')
        self.assertEqual(svc['environment']['PILOT_MODEL_NETWORK'], 'external')
        self.assertEqual(set(svc['networks']), {'models','outbound'})
        self.assertNotIn('ports',svc)
        self.assertTrue(cloud['networks']['models']['internal'])
        for model in (False,True):
            spec = render('-f',str(APP/'compose.pilot-model.yaml')) if model else render()
            self.assertEqual(set(spec['services']), {'observatory'})
            svc = spec['services']['observatory']
            self.assertEqual(svc['image'], 'observatory:local-'+REVISION)
            self.assertEqual(svc['pull_policy'], 'never')
            self.assertNotIn('build', svc)
            self.assertEqual(svc['entrypoint'], ['python', '-B', '-m', 'observatory._pilot'])
            self.assertEqual(svc['environment']['PILOT_SEMANTIC_THEMES'],'off')
            self.assertNotIn('ports', svc)
            self.assertTrue(svc['read_only'])
            self.assertEqual(svc['cap_drop'], ['ALL'])
            self.assertEqual(svc['user'], '1234:1234')
            self.assertTrue(all(k.startswith('PILOT_') for k in svc['environment']))
            for switch in ('PILOT_READER','PILOT_CAPTURE_SCOPE','PILOT_PROCESS'):
                self.assertEqual(svc['environment'][switch],'off')
            self.assertEqual(svc['command'], ['run'])
            self.assertEqual(svc['healthcheck']['test'][-1], 'check')
            mounts = {v['target']: v for v in svc['volumes']}
            self.assertEqual(set(mounts),{'/config','/data','/run/keys','/run/sockets'})
            self.assertTrue(mounts['/run/keys']['read_only'])
            for key, spec_mount in mounts.items():
                self.assertEqual(spec_mount['source'],str(self.root/Path(key).name))
                self.assertFalse(spec_mount.get('bind',{}).get('create_host_path'))
            if model:
                self.assertTrue(spec['networks']['models']['internal'])
                self.assertEqual(set(svc['networks']), {'models'})
                self.assertNotIn('network_mode',svc)
            else:
                self.assertEqual(svc['network_mode'], 'none')
                self.assertNotIn('PILOT_MODEL_NETWORK',svc['environment'])
