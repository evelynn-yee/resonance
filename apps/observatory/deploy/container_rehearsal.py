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
        image = 'resonance-observatory-pilot:'+options.revision
        self.assertEqual(self.docker('image', 'inspect', '--format', '{{.Id}}', image), options.image_id)
        self.assertFalse(self.docker('ps', '-aq', '--filter', 'label=com.docker.compose.project='+self.project))
        self.compose('config', '-q')

    def docker(self, *args):
        return subprocess.check_output(['docker', *args], env=self.env, text=True, timeout=300).strip()

    def compose(self, *args):
        self.env['PILOT_ROOT'] = str(self.root)
        return self.docker('compose', '-p', self.project, '--env-file', str(self.tmp/'empty.env'),
                           '-f', str(PILOT), '--profile', '*', *args)

    def install(self, name):
        root = super().install(name)
        (root/'keys').mkdir(mode=0o700)
        (root/'sockets').mkdir(mode=0o700)
        for role in ('web', 'reader', 'writer', 'worker'):
            (root/role/'credential').rename(root/'keys'/role)
            (root/role/'private').rename(root/'sockets'/role)
        (root/'worker/profile.json').rename(root/'profile.json')
        if os.getuid() == 0:
            for path in root.rglob('*'):
                os.chown(path, options.uid, options.gid)
        self.assertLess(len(os.fsencode(root/'sockets/reader/pilot.sock')), 108, 'Use a shorter scratch path')
        return root

    def path(self, role):
        return self.root/'sockets'/role/'pilot.sock'

    def token(self, role):
        return (self.root/'keys'/role).read_text().strip()

    def probe(self, role):
        return bool(self.compose('ps', '--status', 'running', '-q', role))

    @contextmanager
    def service(self, role):
        self.started = True
        self.compose('up', '-d', '--no-build', '--pull', 'never', '--force-recreate',
                     '--wait', '--wait-timeout', '60', role)
        cid = self.compose('ps', '-q', role)
        self.assertEqual(self.docker('inspect', '--format', '{{.Image}}', cid), options.image_id)
        self.assertFalse(self.docker('port', cid))
        if role == 'worker':
            self.assertEqual(self.docker('network', 'inspect', '--format', '{{.Internal}} {{len .Containers}}',
                                         self.project+'_models'), 'true 1')
        else:
            self.assertEqual(self.docker('inspect', '--format', '{{.HostConfig.NetworkMode}}', cid), 'none')
            self.assertEqual(stat.S_IMODE(self.path(role).stat().st_mode), 0o600)
        try:
            yield
        finally:
            self.compose('stop', role)
        self.assertEqual(self.docker('inspect', '--format', '{{.State.ExitCode}}', cid), '0')
        self.assertFalse(self.path(role).exists())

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
