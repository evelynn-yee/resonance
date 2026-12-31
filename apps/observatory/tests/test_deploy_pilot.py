"""Run the real pilot processes on disposable Unix sockets; never use a live host."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

import httpx


APP = Path(__file__).resolve().parents[1]
PILOT = APP/'compose.pilot.yaml'
REVISION = 'a'*64
# Run the entry point with temporary mount equivalents. Deny TCP and DNS even
# if a regression attempts inference. Do not inherit the operator's environment.
CHILD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from deploy import pilot

def offline(event, args):
    if event == 'socket.getaddrinfo' or (event in ('socket.bind','socket.connect') and
                                         args[0].family != pilot.socket.AF_UNIX):
        raise AssertionError('network access attempted')
sys.addaudithook(offline)
root = Path(sys.argv[1])
pilot.main(sys.argv[2:], app=root, run=root/sys.argv[-1], config=root/'config', data=root/'data')
'''


def save(path, value):
    path.write_text(value+'\n')
    path.chmod(0o600)


@unittest.skipUnless(PILOT.is_file(), 'private pilot is not part of the scoring release ZIP')
class Pilot(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pilot-')))
        self.prepare()

    def prepare(self):
        self.root = self.install('blue')
        self.env = dict(PILOT_REVISION=REVISION, PILOT_INSTANCE='stage', PILOT_CAPTURE_SCOPE='synthetic',
                        PILOT_PROCESS='local', PILOT_EMBED_MODEL='invented', PILOT_EMBED_REVISION='fixture-1',
                        PILOT_REFLECTION_LIMIT='8',
                        OBSERVATORY_EMBED_URL='invalid-inherited-url', ENABLE_OPENAI='yes',
                        OPENAI_API_KEY='not-a-real-key', LLAMA_ORIGIN='https://invalid.example')

    def install(self, name):
        root = self.tmp/name
        root.mkdir()
        save(root/'REVISION', REVISION)
        for folder in ('config', 'data'):
            (root/folder).mkdir(mode=0o700)
        for role in ('web', 'reader', 'writer', 'worker'):
            (root/role/'private').mkdir(mode=0o700, parents=True)
            save(root/role/'credential', secrets.token_hex(32))
        save(root/'worker/profile.json', json.dumps(dict(url='http://pilot-model:8080', model='fixture')))
        return root

    def path(self, role):
        return self.root/role/'private/pilot.sock'

    def token(self, role):
        return (self.root/role/'credential').read_text().strip()

    def command(self, *args):
        return [sys.executable, '-I', '-B', '-c', CHILD, str(self.root), *args]

    def probe(self, role):
        return subprocess.run(self.command('check', role), cwd=APP, env=self.env,
                              capture_output=True, timeout=10).returncode == 0

    @contextmanager
    def service(self, role):
        with subprocess.Popen(self.command(role), cwd=APP, env=self.env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as proc:
            try:
                deadline = time.monotonic()+15
                while True:
                    if proc.poll() is not None:
                        self.fail(f'{role} exited: {proc.stderr.read()}')
                    if (role == 'worker' or self.path(role).is_socket()) and self.probe(role):
                        break
                    if time.monotonic() >= deadline:
                        self.fail(f'{role} not ready')
                    time.sleep(.08)
                if role != 'worker':
                    self.assertEqual(stat.S_IMODE(self.path(role).stat().st_mode), 0o600)
                yield
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                        self.fail(f'{role} failed to stop gracefully')
            self.assertEqual(proc.returncode, 0, proc.stderr.read())
            self.assertFalse(self.path(role).exists())

    def request(self, role, path, body=None, *, status=200, key=None):
        transport = httpx.HTTPTransport(uds=str(self.path(role)))
        with httpx.Client(transport=transport, base_url='http://localhost', trust_env=False) as client:
            token = self.token(key or role)
            if role == 'web':
                client.auth = ('owner', token)
                client.headers['X-Observatory'] = '1'
            else:
                client.headers['Authorization'] = 'Bearer '+token
            r = client.get(path) if body is None else client.post(path, json=body)
            self.assertEqual(r.status_code, status, path)
            return r.json() if status == 200 else None

    def test_read_capture_disable_and_switch_back(self):
        spaces = '/api/v1/spaces'
        sender = dict(harness='openclaw', instance='stage', kind='human', external_id='fern')
        pair = dict(observer=dict(sender, kind='agent', external_id='kite'), sender=sender)
        with self.service('web'):
            self.request('web', '/notebook', status=401, key='reader')
            sid = self.request('web', spaces, dict(agent='kite'))['id']
            self.env['PILOT_SPACE'] = sid
            base = spaces+'/'+sid
            self.request('web', base+'/identities', dict(subject='fern', label='Fern', previous=0))
            for account in pair.values():
                self.request('web', base+'/links', dict(account=account, subject=account['external_id']))
            notebook = base+'/notebook'

            def control(action):
                gen = self.request('web', notebook)['controls']['generation']
                return self.request('web', notebook+'/controls', dict(action=action, generation=gen))

            def read(**kwargs):
                return self.request('reader', '/local/v1/linked', dict(pair, cue='Paper birds?'), **kwargs)

            with self.service('reader'):
                self.assertFalse(self.path('writer').exists())
                self.assertNotIn('binding', read())
                read(status=403, key='writer')
                with self.service('writer'):
                    control('allow')
                    report = dict(pair, text='Paper birds.', event='b'*64, binding=read()['binding'])
                    observe = '/local/v1/observe'
                    self.request('writer', observe, report, key='reader', status=403)
                    self.assertEqual(self.request('writer', observe, report), {'accepted': True})
                    control('stop')
                    self.assertNotIn('binding', read())
                    self.request('writer', observe, dict(report, event='c'*64), status=403)
                    control('hide')
                    self.assertIsNone(read()['cards'])
                    control('pause')
                    with self.service('worker'):  # all four roles; paused, never contact a model
                        self.assertEqual(self.request('web', notebook)['events'], {'pending': 1})
                    self.assertFalse(self.probe('worker'))
                self.assertFalse(self.probe('writer'))
            self.assertFalse(self.probe('reader'))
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
        result = subprocess.run(self.command('web'), cwd=APP, env=self.env,
                                text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('revision mismatch', result.stderr)

    def test_refuse_unapproved_launch(self):
        self.env['PILOT_SPACE'] = 'e'*32
        (self.root/'reader/private').chmod(0o755)
        save(self.root/'worker/profile.json', json.dumps(dict(url='https://invalid.example', model='fixture')))
        for role, changes, reason in [
                ('web', dict(PILOT_REVISION='b'*40), 'revision mismatch'),
                ('reader', {}, 'private mount ownership'),
                ('writer', dict(PILOT_CAPTURE_SCOPE='off'), 'Capture not authorized'),
                ('worker', dict(PILOT_PROCESS='off'), 'Processing not authorized'),
                ('worker', {}, 'dedicated pilot model origin'),
                ('worker', dict(PILOT_REFLECTION_LIMIT='0'), 'per-dream call limit')]:
            with self.subTest(role=role, reason=reason):
                if 'PILOT_REFLECTION_LIMIT' in changes:
                    save(self.root/'worker/profile.json', json.dumps(dict(url='http://pilot-model:8080', model='fixture')))
                result = subprocess.run(self.command(role), cwd=APP, env=self.env | changes,
                                        text=True, capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reason, result.stderr)
                self.assertFalse(self.path(role).exists())

    def test_compose_config(self):
        env = dict(PATH=os.environ['PATH'], HOME=str(self.tmp), PILOT_ROOT=str(self.root),
                   PILOT_UID='1234', PILOT_GID='1234', PILOT_REVISION=REVISION)
        empty = self.tmp/'empty.env'
        empty.touch()
        for cli in (['docker', 'compose'], ['docker-compose']):
            if shutil.which(cli[0]) and not subprocess.run(cli + ['version'], env=env, capture_output=True,
                                                          timeout=10).returncode:
                break
        else:
            self.skipTest('Docker Compose plugin or standalone validator unavailable')
        cmd = cli + ['--env-file', str(empty), '-f', str(PILOT)]
        def render(*flags):
            return json.loads(subprocess.check_output(cmd+list(flags)+['config', '--format', 'json'],
                                                      env=env, timeout=20))
        self.assertEqual(set(render()['services']), {'web'})
        spec = render('--profile', '*')
        self.assertTrue(spec['networks']['models']['internal'])
        self.assertEqual(set(spec['services']), {'web','reader','writer','worker'})
        for name, svc in spec['services'].items():
            self.assertEqual(svc['image'], 'resonance-observatory-pilot:'+REVISION)
            self.assertNotIn('ports', svc)
            self.assertTrue(svc['read_only'])
            self.assertEqual(svc['cap_drop'], ['ALL'])
            self.assertEqual(svc['user'], '1234:1234')
            self.assertTrue(all(k.startswith('PILOT_') for k in svc['environment']))
            mounts = {v['target']: v for v in svc['volumes']}
            self.assertTrue(mounts['/run/credential']['read_only'])
            self.assertEqual(mounts['/run/credential']['source'], str(self.root/'keys'/name))
            if name != 'worker':
                self.assertEqual(svc['network_mode'], 'none')
                self.assertEqual(mounts['/run/private']['source'], str(self.root/'sockets'/name))
            else:
                self.assertEqual(set(svc['networks']), {'models'})
                self.assertNotIn('/run/private', mounts)
