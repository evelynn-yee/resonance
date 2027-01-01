"""Offline beta channel regression tests. No real registry or Docker access."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import beta as b

HOST = 'git.example.org'
OWNER = 'lab'
REPO = 'lab/resonance'
REV = 'a' * 64
OLD = 'b' * 64
IID = 'sha256:' + '1' * 64
PUSH = dict(BETA_EVENT='push', BETA_REF=b.BRANCH, BETA_SHA=REV, BETA_BEFORE=OLD)
MANUAL = dict(PUSH, BETA_EVENT='workflow_dispatch', BETA_COMPONENT='forge', BETA_ACTION='rehearse')


class Selection(unittest.TestCase):
    def test_push_range_with_rename(self):
        paths = b'apps/observatory/a\0apps/forge/b\0README.md\0'
        with patch('beta.git') as git, patch('beta.subprocess.check_output', return_value=paths) as diff:
            self.assertEqual(b.selection(PUSH, REV), ['observatory', 'forge'])
            git.assert_called_once_with('merge-base', '--is-ancestor', OLD, REV)
            self.assertEqual(diff.call_args.args[0], ['git', 'diff', '--name-only', '--no-renames',
                                                       '-z', OLD, REV, '--'])

    def test_changed_and_shared_inputs(self):
        self.assertEqual(b.affected(['docs/releases.md', 'README.md']), [])
        self.assertEqual(b.affected(['apps/observatory/Dockerfile']), ['observatory'])
        self.assertEqual(b.affected(['apps/distillery/a', 'apps/distillery/b']), ['distillery'])
        for path in ['scripts/bundle.py', 'contracts/example', '.gitea/workflows/beta.yml']:
            self.assertEqual(b.affected([path]), list(b.IMAGES))
        self.assertEqual(b.selection(dict(PUSH, BETA_BEFORE='0' * 64), REV), list(b.IMAGES))

    def test_manual_and_wrong_events(self):
        self.assertEqual(b.selection(MANUAL, REV), ['forge'])
        self.assertEqual(b.selection(dict(MANUAL, BETA_COMPONENT='all'), REV), list(b.IMAGES))
        for key, val in [('BETA_REF', 'refs/heads/development'),
                         ('BETA_REF', 'refs/heads/main'), ('BETA_REF', 'refs/tags/forge/v0.2.1'),
                         ('BETA_SHA', OLD), ('BETA_EVENT', 'pull_request'), ('BETA_COMPONENT', 'oops'),
                         ('BETA_ACTION', 'push')]:
            with self.assertRaises(RuntimeError):
                b.selection(dict(MANUAL, **{key: val}), REV)
        for base in ['--help', 'bad', '', '1' * 40]:
            with self.assertRaises(RuntimeError):
                b.selection(dict(PUSH, BETA_BEFORE=base), REV)

    def test_workflow_scope_and_secret_boundary(self):
        text = (b.ROOT / '.gitea/workflows/beta.yml').read_text()
        cpu = (b.ROOT / '.gitea/workflows/tests.yml').read_text()
        self.assertIn('branches: [main, develop]', cpu)
        self.assertIn('branches: [develop]', text)
        self.assertIn("gitea.ref == 'refs/heads/develop'", text)
        self.assertNotIn('pull_request', text)
        self.assertNotIn('PUBLISH_IMAGES', text)
        self.assertNotIn('secrets.', text.split('scripts/beta.py prepare')[0])
        self.assertIn('success() && steps.plan.outputs.apps', text)
        self.assertIn('persist-credentials: false', text)
        self.assertIn('fetch-depth: 0', text)

    def test_publish_requires_switch_and_manual_intent(self):
        env = dict(MANUAL, REGISTRY=HOST, SERVER_URL='https://' + HOST, REPO=REPO,
                   REGISTRY_USER='bot', REGISTRY_TOKEN='fake', PUBLISH_IMAGES='true')
        with patch('sys.argv', ['beta.py', 'publish']), patch('beta.package'), \
                patch('beta.git', side_effect=lambda cmd, *a: REV if cmd == 'rev-parse' else ''), \
                patch('beta.publish') as publish:
            for changes in [dict(PUBLISH_BETAS='true'), dict(BETA_ACTION='publish'),
                            dict(BETA_ACTION='publish', PUBLISH_BETAS='true', REGISTRY_TOKEN=''),
                            dict(BETA_ACTION='publish', PUBLISH_BETAS='true', SERVER_URL='https://elsewhere')]:
                with patch.dict(os.environ, dict(env, **changes), clear=True), self.assertRaises(RuntimeError):
                    b.main()
            publish.assert_not_called()
            for event in [dict(BETA_ACTION='publish'), dict(BETA_EVENT='push', BETA_BEFORE='0' * 64)]:
                with patch.dict(os.environ, dict(env, PUBLISH_BETAS='true', **event), clear=True):
                    b.main()
                    self.assertNotIn('REGISTRY_TOKEN', os.environ)
            self.assertEqual(publish.call_count, 2)


class Packages(unittest.TestCase):
    def test_standalone_beta_and_stable_separation(self):
        for app in b.IMAGES:
            images, assets = b.package(app, REV, HOST, OWNER)
            name = f'{app}-beta-{REV}.zip'
            self.assertEqual(assets[name + '.sha256'], f'{sha256(assets[name]).hexdigest()}  {name}\n'.encode())
            with ZipFile(BytesIO(assets[name])) as archive:
                self.assertIsNone(archive.testzip())
                self.assertNotIn(app + '/.env', archive.namelist())
                example = 'env.example' if app == 'forge' else '.env.example'
                settings = archive.read(f'{app}/{example}').decode()
                self.assertIn(f'DATA_PATH=/mnt/cache/appdata/{app}-beta/data', settings)
                self.assertRegex(settings, r'_PORT=1876[567]\n')
                if app != 'forge':
                    self.assertIn(f'CONFIG_PATH=/mnt/cache/appdata/{app}-beta/config', settings)
                for filename in ['compose.registry.yaml', 'compose.yaml']:
                    compose = archive.read(f'{app}/{filename}').decode()
                    self.assertIn('image: ' + images[0][2] + '\n', compose)
                    self.assertNotIn('build:', compose)
                for _, dockerfile, ref in images:
                    self.assertIn(f'{app}/{dockerfile}', archive.namelist())
                    self.assertTrue(ref.endswith(':beta-' + REV))
                    self.assertIn(ref, archive.read(app + '/BETA.txt').decode())
                if app == 'forge':
                    self.assertEqual(len(images), 2)
                    self.assertIn(images[1][2], archive.read('forge/forge/training_image.py').decode())
                    self.assertIn('TRAINING_IMAGE,', archive.read('forge/forge/worker.py').decode())
                    self.assertIn('VERSION = ', archive.read('forge/forge/protocol.py').decode())
            self.assertNotIn('beta-', (b.ROOT / 'apps' / app / 'compose.yaml').read_text())

    def test_package_upload_retry_requires_public_readback(self):
        for status, content, ok in [(201, b'zip', True), (409, b'zip', True), (409, b'bad', False),
                                    (201, b'zip!', False), (403, b'zip', False), (302, b'zip', False)]:
            with patch('beta.http.client.HTTPSConnection') as connection:
                put, get = Mock(), Mock()
                connection.side_effect = [put, get]
                put.getresponse.return_value.status = status
                get.getresponse.return_value.status = 200
                get.getresponse.return_value.read.return_value = content
                args = (HOST, OWNER, 'bot', 'fake', 'forge', REV, {'file.zip': b'zip'})
                if ok:
                    b.upload(*args)
                    path = f'/api/packages/lab/generic/resonance-forge-beta/beta-{REV}/file.zip'
                    self.assertEqual(put.request.call_args.args[:3], ('PUT', path, b'zip'))
                    get.request.assert_called_once_with('GET', path)
                else:
                    with self.assertRaises(RuntimeError):
                        b.upload(*args)

    def test_tip_and_protection(self):
        with patch('beta.http.client.HTTPSConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            for protected, tip in [(False, REV), (True, OLD), (True, REV)]:
                response.read.return_value = json.dumps(dict(name='develop', protected=protected,
                                                              commit={'id': tip}))
                if protected and tip == REV:
                    b.current(HOST, REPO, REV)
                    self.assertEqual(conn.return_value.request.call_args.args[:2],
                                     ('GET', f'/api/v1/repos/{REPO}/branches/develop'))
                else:
                    with self.assertRaises(RuntimeError):
                        b.current(HOST, REPO, REV)


class Publication(unittest.TestCase):
    def setUp(self):
        out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch('beta.OUT', out))
        self.refs = [f'{HOST}/lab/forge-{part}:beta-{REV}' for part in ['controller', 'training']]
        self.packages = {'forge': ([(None, None, ref) for ref in self.refs], {'x.zip': b'ok'})}
        self.dest = out / 'forge'
        self.dest.mkdir()
        (self.dest / 'x.zip').write_bytes(b'ok')
        (self.dest / 'checked.json').write_text(json.dumps({'revision': REV,
                                                            'images': dict.fromkeys(self.refs, IID)}))
        self.calls = Mock()
        for name in ['current', 'push_images', 'upload', 'registry.authorize', 'registry.manifest',
                     'registry.manifest_bytes', 'registry.put_beta', 'registry.put_alias']:
            mock = self.enterContext(patch('beta.' + name))
            self.calls.attach_mock(mock, name.split('.')[-1])
        self.data = b'index'
        self.digest = 'sha256:' + sha256(self.data).hexdigest()
        self.calls.manifest_bytes.return_value = self.data
        self.calls.push_images.return_value = [ref.split(':beta-')[0] + '@' + self.digest for ref in self.refs]
        self.calls.manifest.side_effect = [None] * 5 + [self.digest, None, self.digest]

    def publish(self):
        b.publish(self.packages, REV, HOST, REPO, 'bot', 'fake', '')

    def test_verified_pair_only_then_promote(self):
        self.publish()
        self.assertEqual(self.calls.put_beta.call_count, 2)
        self.assertEqual(self.calls.current.call_count, 2)
        self.calls.put_alias.assert_not_called()
        order = [c[0] for c in self.calls.mock_calls]
        self.assertLess(order.index('push_images'), order.index('upload'))
        self.assertLess(order.index('upload'), order.index('put_beta'))
        self.assertEqual([c.args[1] for c in self.calls.put_beta.call_args_list],
                         ['lab/forge-controller', 'lab/forge-training'])

    def test_partial_retry_does_not_overwrite_commit(self):
        self.calls.manifest.side_effect = [self.digest, None, self.digest, None, self.digest, None, self.digest]
        self.publish()
        self.assertEqual(self.calls.push_images.call_args.args[-2:], ({self.refs[0]: self.digest}, REV))
        self.assertEqual(self.calls.put_beta.call_count, 1)

    def test_receipt_and_zip_tampering(self):
        (self.dest / 'x.zip').write_bytes(b'bad')
        with self.assertRaisesRegex(RuntimeError, 'bundle changed'):
            self.publish()
        (self.dest / 'checked.json').write_text(json.dumps(dict(revision=REV, images={self.refs[0]: IID})))
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            self.publish()
        self.calls.push_images.assert_not_called()

    def test_failed_upload(self):
        self.calls.upload.side_effect = RuntimeError('upload')
        with self.assertRaisesRegex(RuntimeError, 'upload'):
            self.publish()
        self.calls.put_beta.assert_not_called()

    def test_superseded_after_build(self):
        self.calls.current.side_effect = [None, RuntimeError('superseded')]
        with self.assertRaisesRegex(RuntimeError, 'superseded'):
            self.publish()
        self.calls.put_beta.assert_not_called()

    def test_bad_second_manifest(self):
        self.calls.manifest_bytes.side_effect = [self.data, b'wrong']
        with self.assertRaisesRegex(RuntimeError, 'digest mismatch'):
            self.publish()
        self.calls.put_beta.assert_not_called()

    def test_racing_alias(self):
        self.calls.manifest.side_effect = [None] * 4 + ['unexpected']
        with self.assertRaisesRegex(RuntimeError, 'Concurrent'):
            self.publish()
        self.calls.put_beta.assert_not_called()

    def test_failed_readback(self):
        self.calls.manifest.side_effect = [None] * 6
        with self.assertRaisesRegex(RuntimeError, 'verification failed'):
            self.publish()
        self.assertEqual(self.calls.put_beta.call_count, 1)


class Alias(unittest.TestCase):
    def test_beta_writer_has_no_variable_tag(self):
        with patch('registry.http.client.HTTPSConnection') as conn:
            conn.return_value.getresponse.return_value.status = 201
            data = json.dumps({'mediaType': b.registry.ACCEPT.split(', ')[0]}).encode()
            b.registry.put_beta(HOST, 'lab/a', 'fake', data)
            self.assertEqual(conn.return_value.request.call_args.args[:3],
                             ('PUT', '/v2/lab/a/manifests/beta', data))
            with self.assertRaises(ValueError):
                b.registry.put_alias(HOST, 'lab/a', 'beta', 'fake', data)


if __name__ == '__main__':
    unittest.main(buffer=True)
