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
import json, os, shutil, stat, sys, unittest
from observatory import maintenance
from contextlib import redirect_stdout
from io import StringIO

class Fixture(PilotIO, unittest.TestCase):
    pass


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
        f.install(pair)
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
        for file in ('keys', 'sockets'):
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
    if os.environ.get('GITEA_ACTIONS') != 'true' or not re.fullmatch('[0-9a-f]{64}', revision):
        raise ValueError('Expected pinned Gitea Actions checkout')
    head = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
    if head != revision:
        # Only the separate numbered-release recovery job can check out main
        # while rebuilding an unchanged app from an earlier protected tag.
        tag = os.environ.get('RELEASE_TAG', '')
        if not (os.environ.get('RELEASE_EVENT') == 'workflow_dispatch'
                and os.environ.get('TAG_REF') == 'refs/heads/main'
                and re.fullmatch(r'observatory/v[0-9]+\.[0-9]+\.[0-9]+', tag)
                and re.fullmatch('[1-9][0-9]*', os.environ.get('DRAFT_ID', ''))
                and subprocess.check_output(['git','rev-parse','refs/remotes/origin/main'], text=True).strip() == head
                and subprocess.check_output(['git','rev-parse','--verify','refs/tags/'+tag+'^{commit}'],
                                            text=True).strip() == revision):
            raise ValueError('Expected pinned Gitea Actions checkout')
        subprocess.run(['git','merge-base','--is-ancestor',revision,head], check=True)
        subprocess.run(['git','diff','--quiet',revision,head,'--','apps/observatory',
                        'docs/pilot-deployment.md','docs/notebook-maintenance.md'], check=True)
    # A sanity check, not proof of authority: only a trusted disposable runner
    # may supply the Docker endpoint. Reject bare host engines before building.
    info = subprocess.check_output(['docker','info','--format',
        '{{.OSType}} {{.Architecture}} {{.OperatingSystem}}'], env=daemon_env(), text=True).strip()
    if not info.startswith('linux x86_64 ') or '(containerized)' not in info:
        raise ValueError('Expected isolated Linux x86-64 DinD, not a host engine')


class Runner(host.Containers):
    channel = None

    def setUp(self):
        self.project = 'obs-smoke-'+secrets.token_hex(12)
        self.tmp = Path('/tmp')/self.project  # daemon namespace, NOT a job path
        self.local = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = daemon_env()
        self.env['HOME'] = str(self.local)
        self.expected_image = image_id
        self.image = 'observatory:local-'+revision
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
        if self.channel:
            self.prepare_channel()
        self.compose('config', '-q')
        print('Isolated Compose project:',self.project,flush=True)

    def prepare_channel(self):
        # Exercise the extracted files, not a second copy of the checkout's
        # Compose plan. Only substitute the not-yet-published image locally.
        pin = self.env['PILOT_REVISION']
        self.assertEqual(self.channel.with_name('REVISION').read_text().strip(), pin)
        override = self.local/'image.json'
        override.write_text(json.dumps({'services': {'observatory': {'image': self.image}}}))
        for process in ('roles', 'off'):
            self.env['PILOT_PROCESS'] = process
            source = json.loads(self.compose('config', '--format', 'json', files=super().files()))
            shipped = json.loads(self.compose('config', '--format', 'json', files=super().files(self.channel)))
            service = shipped['services']['observatory']
            self.assertRegex(service['image'], rf'^[^/]+/[^/]+/observatory:((beta|stable)-{pin}|[0-9]+\.[0-9]+\.[0-9]+)$')
            self.assertEqual(service.get('pull_policy', 'missing'), 'missing')
            service['image'] = self.image
            self.assertEqual(json.loads(self.compose('config', '--format', 'json')), shipped)
            # All other settings, including daemon-side mounts and the private
            # worker network, must match the reviewed source rehearsal.
            service['pull_policy'] = 'never'
            self.assertEqual(shipped, source)

    def files(self):
        if self.channel:
            return super().files(self.channel) + ['-f', str(self.local/'image.json')]
        return super().files()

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

    def compose(self, *args, files=None):
        self.env['PILOT_ROOT'] = str(self.root)
        return self.docker('compose','-p',self.project,'--env-file',str(self.local/'empty.env'),
                           *(files if files is not None else self.files()),*args)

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
    if len(sys.argv) not in (3, 4):
        sys.exit('Usage: runner_rehearsal.py REVISION {--preflight | IMAGE_ID [COMPOSE_YAML]}')
    revision, image_id = sys.argv[1:3]
    verify_runner(revision)
    if image_id == '--preflight' and len(sys.argv) == 3:
        sys.exit(0)
    if not re.fullmatch('sha256:[a-f0-9]{64}', image_id):
        sys.exit('Missing pinned image ID')
    case = Runner('test_runner')
    if len(sys.argv) == 4:
        case.channel = Path(sys.argv[3]).resolve(strict=True)
    result = unittest.TextTestRunner(verbosity=2).run(case)
    sys.exit(not result.wasSuccessful() or bool(result.skipped))
