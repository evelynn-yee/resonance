"""Exercise the daemon probe over stdin against real processes, without Docker."""
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import shutil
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


@unittest.skipUnless(ENTRY.is_file(), 'CI runner unavailable')
class Rehearsal(unittest.TestCase):
    def test_source_build_pins_and_existing_tag_refusal(self):
        scripts = ENTRY.parents[3]/'scripts'
        app = ENTRY.parents[1]
        base, = (line[5:] for line in (scripts/'pilot-ci').read_text().splitlines() if line.startswith('base='))
        self.assertRegex(base, r'^python:3\.13-slim@sha256:[a-f0-9]{64}$')
        self.assertIn('ARG PYTHON_BASE='+base, (app/'Dockerfile').read_text().splitlines())
        self.assertTrue((app/'observatory/_pilot.py').is_file())
        # Stub both CLIs so even a failing test cannot reach a Docker daemon.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        revision = 'f'*64
        (tmp/'git').write_text(f'#!/bin/sh\nif [ "$1" = rev-parse ]; then echo {revision}; fi\n')
        (tmp/'docker').write_text('#!/bin/sh\necho "$*" >> "$LOG"\necho existing\n')
        (tmp/'dirname').symlink_to(shutil.which('dirname'))
        for cmd in ('git', 'docker'):
            (tmp/cmd).chmod(0o700)
        result = subprocess.run(['bash', str(scripts/'pilot-build'), base], capture_output=True, text=True,
                                executable=shutil.which('bash'), env={'PATH':str(tmp), 'LOG':str(tmp/'log')}, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not overwriting', result.stderr)
        self.assertEqual((tmp/'log').read_text().splitlines(),
                         ['image ls -q --no-trunc --filter reference=observatory:local-'+revision])

    def test_channel_uses_shipped_compose_and_only_changes_image(self):
        from test_deploy_pilot import compose_cli
        case = runner.Runner('test_runner')
        case.local = Path(self.enterContext(tempfile.TemporaryDirectory()))
        case.project = 'obs-smoke-fixture'
        case.root = case.local/'blue'
        case.env = dict(PATH=os.environ['PATH'], HOME=str(case.local), PILOT_UID='1000', PILOT_GID='1000',
                        PILOT_REVISION='a'*64, PILOT_PROCESS='off')
        case.image = 'observatory:local-'+case.env['PILOT_REVISION']
        (case.local/'empty.env').touch()
        cli = compose_cli(case.env)

        def config(command, *args):
            self.assertEqual(command, 'compose')
            self.assertEqual(args[-3:], ('config', '--format', 'json'))
            return subprocess.check_output([*cli, *args], env=case.env, text=True, timeout=20)

        case.docker = config
        case.channel = case.local/'unpacked/compose.yaml'
        case.channel.parent.mkdir()
        model = runner.host.PILOT.with_name('compose.pilot-model.yaml')
        shutil.copy(model, case.channel.parent/model.name)
        revision = case.channel.with_name('REVISION')
        revision.write_text(case.env['PILOT_REVISION']+'\n')
        template = runner.host.PILOT.read_text().replace('name: observatory-pilot', 'name: observatory-beta')
        template = template.replace('observatory:local-${PILOT_REVISION:?Set the full build commit}',
                                    'registry.example/team/observatory:beta-'+case.env['PILOT_REVISION'])
        for policy in ('', '    pull_policy: missing\n'):
            channel = template.replace('    pull_policy: never\n', policy)
            case.channel.write_text(channel)
            case.prepare_channel()
            self.assertEqual(case.env['PILOT_PROCESS'], 'off')
            self.assertEqual(case.channel.read_text(), channel)
            self.assertEqual(case.files()[1], str(case.channel))
            self.assertEqual(json.loads(Path(case.files()[-1]).read_text()),
                             {'services': {'observatory': {'image': case.image}}})
        for bad in (template, channel.replace('beta-'+'a'*64, 'beta-'+'b'*64),
                    channel.replace('${PILOT_ROOT}/data', '/wrong/data')):
            case.channel.write_text(bad)
            with self.assertRaises(AssertionError):
                case.prepare_channel()
        revision.write_text('b'*64)
        case.channel.write_text(channel)
        with self.assertRaises(AssertionError):
            case.prepare_channel()

    def test_manual_dispatch_requires_reviewed_branch_tip(self):
        workflow = (ENTRY.parents[3]/'.gitea/workflows/observatory-pilot.yml').read_text()
        # Check the complete condition: a substring check could miss an extra
        # alternative that bypasses the manual event or the reviewed SHA.
        gate, = (line.strip() for line in workflow.splitlines() if line.strip().startswith('if:'))
        self.assertEqual(gate, "if: ${{ gitea.event_name == 'workflow_dispatch' && "
                               "(gitea.ref == 'refs/heads/ci/observatory-pilot' || "
                               "gitea.ref == 'refs/heads/main' || gitea.ref == 'refs/heads/develop') "
                               "&& gitea.event.inputs.revision == gitea.sha }}")
        self.assertIn('test "$EXPECTED" = "$EVENT_SHA"', workflow)
        self.assertIn('test "$(git rev-parse HEAD)" = "$EXPECTED"', workflow)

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

    def test_numbered_recovery_checks_tag_ancestry_and_unchanged_inputs(self):
        head, revision = 'a'*64, 'b'*64
        env = dict(GITEA_ACTIONS='true', TAG_REF='refs/heads/main', RELEASE_EVENT='workflow_dispatch',
                   RELEASE_TAG='observatory/v1.2.3', DRAFT_ID='17')
        info = 'linux x86_64 Alpine (containerized)'
        with patch.dict(os.environ, env, clear=True), patch.object(subprocess, 'run') as run:
            with patch.object(subprocess,'check_output',side_effect=[head,head,revision,info]):
                runner.verify_runner(revision)
            self.assertEqual(run.call_args_list[0].args[0], ['git','merge-base','--is-ancestor',revision,head])
            self.assertIn('apps/observatory', run.call_args.args[0])
            self.assertTrue(run.call_args.kwargs['check'])
            with patch.object(subprocess,'check_output',side_effect=[head,head,'d'*64]):
                with self.assertRaises(ValueError):
                    runner.verify_runner(revision)
            for key in ('TAG_REF','DRAFT_ID','RELEASE_TAG','RELEASE_EVENT'):
                with patch.dict(os.environ, {key:''}), patch.object(subprocess,'check_output',return_value=head):
                    with self.assertRaises(ValueError):
                        runner.verify_runner(revision)

    def test_host_launcher_validates_arguments_before_docker(self):
        result = subprocess.run([sys.executable,'-I','-B',str(ENTRY.with_name('container_rehearsal.py')),
                                 'f'*64, 'sha256:'+'a'*64, '--scratch','/tmp','--uid','0'],
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertIn('Use a non-root UID',result.stderr)

    def test_worker_rehearsal_uses_private_model_network_only(self):
        case = runner.Runner('test_runner')
        case.env = {}
        case.configure('web')
        self.assertEqual(len(case.files()), 2)
        case.configure('web', 'worker')
        self.assertEqual(case.env['PILOT_PROCESS'], 'roles')
        self.assertEqual(Path(case.files()[-1]).name, 'compose.pilot-model.yaml')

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
        case.env = {}
        case.project, case.expected_image = 'obs-smoke-fixture', 'sha256:'+'d'*64
        case.compose = Mock(side_effect=['', 'web-id', '', ''])
        case.docker = Mock(side_effect=[case.expected_image, '', 'healthy', 'none', '0', '', ''])
        case.helper = Mock(side_effect=[0o600, None, None, None, None, None, None])
        with case.service('web'):
            pass
        case.dispose()
        self.assertEqual(case.compose.call_args_list[0].args[-1], 'observatory')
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

            @contextmanager
            def service(self, *roles):
                if not (self.root/'REVISION').exists():
                    (self.root/'REVISION').write_text(self.env['PILOT_REVISION'])
                with runner.host.Pilot.service(self,*roles):
                    yield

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
