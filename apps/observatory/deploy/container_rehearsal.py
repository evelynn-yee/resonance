"""Exercise a prebuilt local image on disposable mounts. No pulls, ports or model."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tests'))
from test_deploy_pilot import PILOT, Pilot


class Containers(Pilot):
    def setUp(self):
        self.expected_image = options.image_id
        self.project = 'obs-smoke-'+secrets.token_hex(12)
        self.tmp = Path(tempfile.mkdtemp(dir=options.scratch, prefix='obs-'))
        self.started = False
        self.addCleanup(self.dispose)
        print(f'Disposable project {self.project} under {self.tmp}', flush=True)
        self.prepare()
        self.env = {k: v for k, v in self.env.items() if k.startswith('PILOT_')}
        self.env.update(PATH=os.environ['PATH'], HOME=str(self.tmp), PILOT_UID=str(options.uid),
                        PILOT_GID=str(options.gid), PILOT_REVISION=options.revision,
                        DOCKER_HOST='unix:///var/run/docker.sock')
        (self.tmp/'empty.env').touch()
        image = 'observatory:local-'+options.revision
        self.assertEqual(self.docker('image', 'inspect', '--format', '{{.Id}}', image), self.expected_image)
        self.assertFalse(self.docker('ps', '-aq', '--filter', 'label=com.docker.compose.project='+self.project))
        self.compose('config', '-q')

    def docker(self, *args):
        return subprocess.check_output(['docker', *args], env=self.env, text=True, timeout=300).strip()

    def compose(self, *args):
        self.env['PILOT_ROOT'] = str(self.root)
        return self.docker('compose', '-p', self.project, '--env-file', str(self.tmp/'empty.env'),
                           *self.files(), *args)

    def files(self, base=PILOT):
        flags = ['-f', str(base)]
        if self.env.get('PILOT_PROCESS') == 'roles':
            flags += ['-f', str(base.with_name('compose.pilot-model.yaml'))]
        return flags

    def install(self, name):
        root = super().install(name)
        if os.getuid() == 0:
            for path in root.rglob('*'):
                os.chown(path, options.uid, options.gid)
        self.assertLess(len(os.fsencode(root/'sockets/reader/pilot.sock')), 108, 'Use a shorter scratch path')
        return root

    def socket_mode(self, role):
        path = self.path(role)
        if path.exists():
            self.assertTrue(path.is_socket())
            return stat.S_IMODE(path.stat().st_mode)

    @contextmanager
    def service(self, *roles):
        self.configure(*roles)
        self.started = True
        self.compose('up', '-d', '--no-build', '--pull', 'never', '--force-recreate',
                     '--wait', '--wait-timeout', '90', 'observatory')
        cid = self.compose('ps', '-q')
        self.assertEqual(len(cid.splitlines()), 1)
        self.assertEqual(self.docker('inspect', '--format', '{{.Image}}', cid), self.expected_image)
        self.assertFalse(self.docker('port', cid))
        self.assertEqual(self.docker('inspect', '--format', '{{.State.Health.Status}}', cid), 'healthy')
        if 'worker' in roles:
            self.assertEqual(self.docker('network', 'inspect', '--format', '{{.Internal}} {{len .Containers}}',
                                         self.project+'_models'), 'true 1')
        else:
            self.assertEqual(self.docker('inspect', '--format', '{{.HostConfig.NetworkMode}}', cid), 'none')
        for role in ('web','reader','writer'):
            self.assertEqual(self.socket_mode(role), 0o600 if role in roles else None)
        try:
            yield
        finally:
            self.compose('stop', 'observatory')
        self.assertEqual(self.docker('inspect', '--format', '{{.State.ExitCode}}', cid), '0')
        for role in ('web','reader','writer'):
            self.assertIsNone(self.socket_mode(role))
        # Remove the optional private network before reverting to web alone.
        if 'worker' in roles:
            self.compose('down')

    def dispose(self):
        # If Docker can't confirm removal, retain the mounts for safe recovery.
        if self.started:
            self.compose('down')
            self.assertFalse(self.compose('ps', '-aq'))
        shutil.rmtree(self.tmp)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('revision', help='full 40- or 64-hex commit of the prebuilt image')
    p.add_argument('image_id', help='expected sha256:… local image ID')
    p.add_argument('--scratch', type=Path, required=True, help='trusted existing local scratch directory')
    p.add_argument('--uid', type=int, default=os.getuid())
    p.add_argument('--gid', type=int, default=os.getgid())
    options = p.parse_args()
    if not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', options.revision) or not re.fullmatch('sha256:[a-f0-9]{64}', options.image_id):
        p.error('Supply the pinned commit and image ID')
    if options.uid <= 0 or options.gid <= 0 or (os.getuid() and (options.uid,options.gid) != (os.getuid(),os.getgid())):
        p.error('Use a non-root UID and GID (your own unless administering as root)')
    if not options.scratch.is_dir() or options.scratch.resolve() != options.scratch or not PILOT.is_file():
        p.error('Use a real absolute scratch directory and a complete pilot checkout')
    result = unittest.TextTestRunner(verbosity=2).run(Containers('test_read_capture_disable_and_switch_back'))
    sys.exit(not result.wasSuccessful() or bool(result.skipped))
