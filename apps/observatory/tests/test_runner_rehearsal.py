"""Exercise the daemon probe over stdin against real processes, without Docker."""
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ENTRY = Path(__file__).resolve().parents[1]/'deploy'/'runner_rehearsal.py'
if ENTRY.is_file():
    spec = importlib.util.spec_from_file_location('runner_rehearsal', ENTRY)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)


@unittest.skipUnless(ENTRY.is_file(), 'CI runner not shipped in the scoring ZIP')
class Rehearsal(unittest.TestCase):
    def test_guard(self):
        revision = 'f'*64
        with patch.dict(os.environ, {'GITEA_ACTIONS':'true','OPENAI_API_KEY':'fixture'}, clear=True):
            self.assertNotIn('OPENAI_API_KEY',runner.daemon_env())
            for info in ('linux x86_64 Debian', 'linux aarch64 Alpine (containerized)'):
                with patch.object(subprocess,'check_output',side_effect=[revision,info]):
                    with self.assertRaises(ValueError):
                        runner.verify_runner(revision)
            with patch.object(subprocess,'check_output',side_effect=[revision,'linux x86_64 Alpine (containerized)']):
                runner.verify_runner(revision)
            with patch.object(subprocess,'check_output',return_value='a'*64):
                with self.assertRaises(ValueError):
                    runner.verify_runner(revision)

    def test_host_launcher_validates_arguments_before_docker(self):
        result = subprocess.run([sys.executable,'-I','-B',str(ENTRY.with_name('container_rehearsal.py')),
                                 'f'*64, 'sha256:'+'a'*64, '--scratch','/tmp','--uid','0'],
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertIn('Use a non-root UID',result.stderr)

    def test_probe_arguments(self):
        case = runner.Runner('test_runner')
        case.tmp = Path('/tmp/obs-smoke-'+'c'*24)
        case.root,case.env,case.program = case.tmp/'blue',{},runner.probe_program()
        iid = 'sha256:'+'2'*64
        with patch.object(runner,'image_id',iid,create=True),patch.object(subprocess,'run') as call:
            call.return_value.returncode = 0
            call.return_value.stdout = 'null'
            case.helper('request', ['reader','/example',{'binding':'SYNTHETIC'}], {})
            cmd = call.call_args.args[0]
            self.assertIn('--network=none',cmd)
            self.assertIn('--cap-drop=ALL',cmd)
            self.assertIn('--user=1000:1000',cmd)
            self.assertIn(iid,cmd)
            self.assertNotIn('SYNTHETIC',str(cmd))
            self.assertNotIn('docker.sock',str(cmd))
            self.assertIn('SYNTHETIC',call.call_args.kwargs['input'])
            case.tmp = Path('/tmp')
            with self.assertRaises(ValueError):
                case.helper('init')

    def test_real_service_command_path_and_cleanup(self):
        case = runner.Runner('test_runner')
        case.project, case.expected_image = 'obs-smoke-fixture', 'sha256:'+'d'*64
        case.compose = Mock(side_effect=['', 'web-id', '', ''])
        case.docker = Mock(side_effect=[case.expected_image, '', 'healthy', 'none', '0', '', ''])
        case.helper = Mock(side_effect=[0o600, None, None])
        with case.service('web'):
            pass
        case.dispose()
        self.assertIn('--no-build', case.compose.call_args_list[0].args)
        self.assertIn('never', case.compose.call_args_list[0].args)
        case.compose.assert_called_with('down')
        case.helper.assert_called_with('clear', pair='blue')
        case.compose,case.docker,case.helper = Mock(return_value='other'),Mock(return_value='wrong'),Mock()
        with self.assertRaises(AssertionError):
            with case.service('web'):
                self.fail('Wrong image reached the test')
        with self.assertRaises(AssertionError):
            case.dispose()  # outstanding containers: keep fixture until teardown
        case.helper.assert_not_called()

    def test_process_roundtrip(self):
        # Use real startup, HTTP, maintenance and fixture logic. Only Docker
        # lifecycle and volume mounts are replaced with isolated processes.
        class Local(runner.Runner):
            def setUp(self):
                self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='ci-')))
                self.program = runner.probe_program().replace("Path('/fixture')",f'Path({str(self.tmp)!r})')
                self.prepare()

            def helper(self, action, *args, pair=None):
                return json.loads(subprocess.check_output([sys.executable,'-B','-c',self.program],
                    text=True,input=json.dumps([action,pair or self.root.name,args]),timeout=20))

            def path(self, role):
                return self.root/'sockets'/role/'pilot.sock'

            @contextmanager
            def service(self, role):
                root = self.root
                if not (root/'REVISION').exists():
                    (root/'REVISION').write_text(self.env['PILOT_REVISION'])
                # Match the container's directory layout using hard links for
                # regular keys and a real directory move for its private socket.
                (root/role).mkdir(exist_ok=True)
                if not (root/role/'credential').exists():
                    os.link(root/'keys'/role,root/role/'credential')
                    if role != 'worker':
                        (root/'sockets'/role).rename(root/role/'private')
                        (root/'sockets'/role).symlink_to(root/role/'private')
                    else:
                        os.link(root/'profile.json',root/role/'profile.json')
                with runner.host.Pilot.service(self,role):
                    yield

            def probe(self,role):
                return runner.host.Pilot.probe(self,role)

            def compose(self,*args):
                self.assertEqual(args,('ps','--status','running','-q'))
                return ''

        with patch.object(runner,'image_id','sha256:'+'1'*64,create=True):
            case = Local('test_runner')
            try:
                case.setUp()
                case.test_runner()
                case.helper('clear')
                self.assertFalse(list(case.tmp.iterdir()))
            finally:
                case.doCleanups()
