"""Manual Gitea job only. The job and its isolated DinD daemon share no paths."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import container_rehearsal as host

# The probe image is the exact tested image, not a second build. Only helper
# processes see the whole synthetic fixture. No credential in argv, logs or CI
# files. Stream the same trusted fixture routines that run on a local host.
PROBE = r'''
from pathlib import Path
import shutil, stat, sys, unittest
from observatory import maintenance
from contextlib import redirect_stdout
from io import StringIO

class Fixture(PilotIO, unittest.TestCase):
    def path(self, role):
        return self.root/'sockets'/role/'pilot.sock'

    def token(self, role):
        return (self.root/'keys'/role).read_text().strip()


def operation(base, action, pair, args):
    os.umask(0o077)
    if action == 'init':
        if base.stat().st_uid != 0 or any(base.iterdir()):
            raise ValueError('Expected fresh daemon scratch')
        base.chmod(0o700)
        os.chown(base, 1000, 1000)
        return
    if base.stat().st_uid != os.getuid() or stat.S_IMODE(base.stat().st_mode) != 0o700:
        raise ValueError('Unexpected fixture permissions')
    if pair not in ('blue', 'green', 'restored'):
        raise ValueError('Invalid synthetic pair')
    f = Fixture()
    f.tmp, f.root = base, base/pair
    if action == 'install':
        arrange(f.install(pair), 1000, 1000)
    elif action == 'mode':
        p = f.path(args[0])
        if p.exists():
            if not p.is_socket():
                raise ValueError('Expected a Unix socket')
            return stat.S_IMODE(p.stat().st_mode)
    elif action == 'request':
        return f.request(*args[0], **args[1])
    elif action == 'cold':
        backup = base/'snapshot'
        dst = base/'restored'
        common = ['--stopped', '--build', args[0]]
        with redirect_stdout(StringIO()):
            maintenance.main(['backup', '--config', str(base/'blue/config'), '--data',
                              str(base/'blue/data'), '--output', str(backup), *common])
            maintenance.main(['validate', '--backup', str(backup), *common])
            maintenance.main(['restore', '--backup', str(backup), '--output', str(dst), *common])
        # Never restore the old service keys. Use fresh credentials and sockets.
        fresh = f.install('fresh')
        arrange(fresh, 1000, 1000)
        for file in ('keys', 'sockets', 'profile.json'):
            (fresh/file).rename(dst/file)
    elif action == 'clear':
        for item in base.iterdir():
            if item.name not in ('blue','green','fresh','snapshot','restored'):
                raise ValueError('Unexpected scratch contents')
            shutil.rmtree(item)
        if any(base.iterdir()):
            raise ValueError('Incomplete cleanup')
    else:
        raise ValueError('Unknown fixture action')
'''


def probe_program():
    # Send just the shared install and HTTP routines. No checkout mounts,
    # runtime pip or inherited controller environment inside the probe.
    shared = (HERE.parent/'tests/pilot_fixture.py').read_text()
    return shared + PROBE + "\nprint(json.dumps(operation(Path('/fixture'), *json.load(sys.stdin))))\n"


def daemon_env():
    return {k: os.environ[k] for k in ('PATH', 'DOCKER_HOST', 'DOCKER_CERT_PATH',
            'DOCKER_TLS_VERIFY', 'DOCKER_TLS', 'DOCKER_API_VERSION') if k in os.environ}


def verify_runner(revision):
    if (os.environ.get('GITEA_ACTIONS') != 'true' or not re.fullmatch('[0-9a-f]{64}', revision)
            or subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip() != revision):
        raise ValueError('Expected pinned Gitea Actions checkout')
    # A sanity check, not proof of authority: only a trusted disposable runner
    # may supply the Docker endpoint. Reject bare host engines before building.
    info = subprocess.check_output(['docker','info','--format',
        '{{.OSType}} {{.Architecture}} {{.OperatingSystem}}'], env=daemon_env(), text=True).strip()
    if not info.startswith('linux x86_64 ') or '(containerized)' not in info:
        raise ValueError('Expected isolated Linux x86-64 DinD, not a host engine')


class Runner(host.Containers):
    def setUp(self):
        self.project = 'obs-smoke-'+secrets.token_hex(12)
        self.tmp = Path('/tmp')/self.project  # daemon namespace, NOT a job path
        self.local = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = daemon_env()
        self.env['HOME'] = str(self.local)
        self.expected_image = image_id
        self.image = 'resonance-observatory-pilot:'+revision
        self.assertEqual(self.docker('image','inspect','--format','{{.Id}}',self.image), image_id)
        self.assertFalse(self.docker('ps','-aq','--filter','label=com.docker.compose.project='+self.project))
        self.started = False
        self.program = probe_program()
        self.helper('init', pair='blue')
        self.root = self.tmp/'blue'
        self.addCleanup(self.dispose)
        transport = self.env
        self.prepare()
        self.env = {k:v for k,v in self.env.items() if k.startswith('PILOT_')}
        self.env.update(transport, PILOT_UID='1000', PILOT_GID='1000', PILOT_REVISION=revision)
        (self.local/'empty.env').touch()
        self.compose('config', '-q')
        print('Isolated Compose project:',self.project,flush=True)

    def helper(self, action, *args, pair=None):
        if not re.fullmatch(r'/tmp/obs-smoke-[a-f0-9]{24}', str(self.tmp)):
            raise ValueError('Unexpected scratch path')
        cmd = ['docker','run','--rm','--pull=never','--network=none','--read-only','--no-healthcheck',
               '--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=48','-i']
        if action == 'init':
            # Only this first call can create the random, empty daemon directory.
            cmd += ['--user=0:0','--cap-add=CHOWN','-v',f'{self.tmp}:/fixture']
        else:
            cmd += ['--user=1000:1000','--mount',f'type=bind,src={self.tmp},dst=/fixture']
        payload = [action, pair or self.root.name, args]
        result = subprocess.run(cmd+[image_id,'python','-B','-c',self.program], env=self.env,
                                input=json.dumps(payload), capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise RuntimeError(f'Fixture {action} failed (exit {result.returncode}); responses withheld')
        return json.loads(result.stdout)

    def install(self, name):
        self.helper('install', pair=name)
        return self.tmp/name

    def request(self, *args, **kwargs):
        return self.helper('request', args, kwargs)

    def socket_mode(self, role):
        return self.helper('mode', role)

    def writer_socket_exists(self):
        return self.socket_mode('writer') is not None

    def compose(self, *args):
        self.env['PILOT_ROOT'] = str(self.root)
        return self.docker('compose','-p',self.project,'--env-file',str(self.local/'empty.env'),
                           '-f',str(host.PILOT),'--profile','*',*args)

    def test_runner(self):
        self.test_read_capture_disable_and_switch_back()
        print('Capture, revocation, shutdown and blue/green/blue recreation passed', flush=True)
        self.assertFalse(self.compose('ps','--status','running','-q'))
        self.helper('cold', image_id)
        self.root = self.tmp/'restored'
        with self.service('web'):
            spaces = '/api/v1/spaces'
            sid = self.env['PILOT_SPACE']
            self.assertEqual([x['id'] for x in self.request('web',spaces)], [sid])
            path = f'{spaces}/{sid}/notebook'
            state = self.request('web',path)
            self.assertEqual(state['events'], {'pending':1})
            self.assertFalse(state['controls']['capture'] or state['controls']['recall'])
            self.assertTrue(state['controls']['paused'])
            rows = self.request('web',path+'/records?view=events')['items']
            self.assertEqual([(x['event'], x['attempts']) for x in rows],[('b'*64,0)])
        print('Verified cold restore with new credentials and capture off',flush=True)

    def dispose(self):
        if self.started:
            self.compose('down')
            self.assertFalse(self.docker('ps','-aq','--filter','label=com.docker.compose.project='+self.project))
            self.assertFalse(self.docker('network','ls','-q','--filter','label=com.docker.compose.project='+self.project))
        self.helper('clear', pair='blue')


if __name__ == '__main__':
    revision, image_id = sys.argv[1:]
    verify_runner(revision)
    if image_id == '--preflight':
        sys.exit(0)
    if not re.fullmatch('sha256:[a-f0-9]{64}', image_id):
        sys.exit('Missing pinned image ID')
    result = unittest.TextTestRunner(verbosity=2).run(Runner('test_runner'))
    sys.exit(not result.wasSuccessful() or bool(result.skipped))
