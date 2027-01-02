"""Offline branch channel regression tests. No real registry or Docker access."""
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
        for path in ['scripts/pilot-ci', 'docs/pilot-deployment.md', 'docs/notebook-maintenance.md']:
            self.assertEqual(b.affected([path]), ['observatory'])
        for path in ['scripts/bundle.py', 'scripts/floating.py', 'contracts/example', '.gitea/workflows/beta.yml']:
            self.assertEqual(b.affected([path]), list(b.IMAGES))
        self.assertEqual(b.selection(dict(PUSH, BETA_BEFORE='0' * 64), REV), list(b.IMAGES))

    def test_manual_and_wrong_events(self):
        for ref in ['refs/heads/develop', 'refs/heads/main']:
            self.assertEqual(b.selection(dict(MANUAL, BETA_REF=ref), REV), ['forge'])
            for sha in ['0' * 64, 'f' * 40, 'g' * 64, 'A' * 64, 'a' * 65]:
                with self.assertRaises(RuntimeError):
                    b.selection(dict(MANUAL, BETA_REF=ref, BETA_SHA=sha), sha)
        self.assertEqual(b.selection(dict(MANUAL, BETA_COMPONENT='all'), REV), list(b.IMAGES))
        for key, val in [('BETA_REF', 'refs/heads/development'),
                         ('BETA_REF', 'refs/heads/main/test'), ('BETA_REF', 'refs/tags/forge/v0.2.1'),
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
        self.assertIn('branches: [main, develop]', text)
        for ref, switch in [('develop', 'PUBLISH_DEVELOP_IMAGES'), ('main', 'PUBLISH_MAIN_IMAGES')]:
            self.assertEqual(text.count(f"gitea.ref == 'refs/heads/{ref}'"), 2)
            self.assertEqual(text.count(f"vars.{switch} == 'true'"), 2)
        self.assertEqual(text.count('secrets.'), 1)
        self.assertIn('secrets.REGISTRY_TOKEN', text)
        self.assertNotIn('gitea.token', text)
        steps = ['sh scripts/release-tools', 'apt-get install -y --no-install-recommends docker-compose',
                 'docker compose version', 'scripts/bootstrap', 'scripts/test', 'scripts/beta.py prepare',
                 'secrets.REGISTRY_TOKEN', 'scripts/beta.py publish']
        self.assertEqual(sorted(steps, key=text.index), steps)
        self.assertNotIn('pull_request', text)
        self.assertNotIn('PUBLISH_IMAGES', text)
        self.assertNotIn('PUBLISH_BETAS', text)
        self.assertNotIn('secrets.', text.split('scripts/beta.py prepare')[0])
        self.assertIn('success() && steps.plan.outputs.apps', text)
        self.assertIn('persist-credentials: false', text)
        self.assertIn('fetch-depth: 0', text)

    def test_publish_requires_switch_and_manual_intent(self):
        for ref, channel in b.CHANNELS.items():
            other = b.STABLE if channel == b.BETA else b.BETA
            env = dict(MANUAL, BETA_REF=ref, REGISTRY=HOST, SERVER_URL='https://' + HOST, REPO=REPO,
                       REGISTRY_USER='bot', REGISTRY_TOKEN='fake', PUBLISH_IMAGES='true')
            env[other.switch] = 'true'
            with patch('sys.argv', ['beta.py', 'publish']), patch('beta.package'), \
                    patch('beta.git', side_effect=lambda cmd, *a: REV if cmd == 'rev-parse' else ''), \
                    patch('beta.publish') as publish:
                enabled = {channel.switch: 'true'}
                requested = dict(enabled, BETA_ACTION='publish')
                for changes in [enabled, dict(BETA_ACTION='publish'),
                                dict(BETA_EVENT='push', BETA_BEFORE='0' * 64),
                                {**requested, channel.switch: 'TRUE'},
                                dict(requested, BETA_EVENT='pull_request'),
                                dict(requested, REGISTRY_TOKEN=''),
                                dict(requested, SERVER_URL='https://elsewhere')]:
                    with patch.dict(os.environ, dict(env, **changes), clear=True), self.assertRaises(RuntimeError):
                        b.main()
                publish.assert_not_called()
                for event in [requested, dict(enabled, BETA_EVENT='push', BETA_BEFORE='0' * 64)]:
                    with patch.dict(os.environ, dict(env, **event), clear=True):
                        b.main()
                        self.assertNotIn('REGISTRY_TOKEN', os.environ)
                        self.assertEqual(publish.call_args.args[-1], channel)
                self.assertEqual(publish.call_count, 2)

    def test_manual_rehearsal_without_switch_or_token(self):
        for ref, channel in b.CHANNELS.items():
            env = dict(MANUAL, BETA_REF=ref, REGISTRY=HOST, SERVER_URL='https://' + HOST, REPO=REPO)
            with patch.dict(os.environ, env, clear=True), patch('sys.argv', ['beta.py', 'prepare']), \
                    patch('beta.git', side_effect=[REV, '']), patch('beta.package', return_value=([], {})), \
                    patch('beta.prepare') as prepare, patch('beta.publish') as publish:
                b.main()
                prepare.assert_called_once_with('forge', [], {}, b.ROOT / 'artifacts' / channel.name / 'forge',
                                                REV, rehearsal=False)
                publish.assert_not_called()


class Packages(unittest.TestCase):
    def test_standalone_beta_and_stable_separation(self):
        for channel in (b.BETA, b.STABLE):
            for app in ('distillery', 'forge'):
                with self.subTest(channel=channel.name, app=app):
                    self.check_archive(app, channel)

    def test_supervised_observatory(self):
        for channel in (b.BETA, b.STABLE):
            with self.subTest(channel=channel.name):
                self.check_archive('observatory', channel)

    def check_archive(self, app, channel):
        images, assets = b.package(app, REV, HOST, OWNER, channel)
        version = f'{channel.name}-{REV}'
        name = f'{app}-{version}.zip'
        self.assertEqual(assets[name + '.sha256'], f'{sha256(assets[name]).hexdigest()}  {name}\n'.encode())
        with ZipFile(BytesIO(assets[name])) as archive:
            def read(path):
                return archive.read(f'{app}/{path}').decode()

            self.assertIsNone(archive.testzip())
            self.assertNotIn(app + '/.env', archive.namelist())
            for filename in ['compose.registry.yaml', 'compose.yaml']:
                compose = read(filename)
                self.assertIn('image: ' + images[0][2] + '\n', compose)
                self.assertNotIn('build:', compose)
            for (_, dockerfile, ref), (image, _) in zip(images, b.IMAGES[app], strict=True):
                self.assertIn(f'{app}/{dockerfile}', archive.namelist())
                self.assertEqual(ref, f'{HOST}/{OWNER}/{image}:{version}')
                self.assertIn(ref, read(channel.name.upper() + '.txt'))
            if app == 'observatory':
                for path in ['setup.sh', 'README.md', 'operator-guide.md', 'maintenance.md', 'set-model.sh',
                             'compose.pilot-model.yaml', 'compose.pilot-openai.yaml', 'observatory/_pilot.py']:
                    self.assertTrue(read(path))
                self.assertNotIn('observatory/.env.example', archive.namelist())
                self.assertNotIn('ports:', read('compose.yaml'))
                self.assertIn('network_mode: none', read('compose.yaml'))
                self.assertIn('PILOT_REVISION=' + REV + '\n', read('pilot.env.example'))
                self.assertIn(f'PILOT_ROOT=/mnt/cache/observatory-{channel.name}\n', read('pilot.env.example'))
                self.assertIn(f'root="$pool/observatory-{channel.name}"', read('setup.sh'))
                self.assertEqual(read('REVISION'), REV + '\n')
                return
            settings = read('env.example' if app == 'forge' else '.env.example')
            self.assertIn(f'DATA_PATH=/mnt/cache/appdata/{app}-{channel.name}/data', settings)
            base = 18766 if channel == b.BETA else 28766
            if app == 'distillery':
                self.assertIn(f'WEB_PORT={base}\n', settings)
                self.assertIn(f'CONFIG_PATH=/mnt/cache/appdata/{app}-{channel.name}/config', settings)
            else:
                self.assertIn(f'FORGE_PORT={base + 1}\n', settings)
                self.assertEqual(len(images), 2)
                self.assertIn(images[1][2], read('forge/training_image.py'))
                self.assertIn('TRAINING_IMAGE,', read('forge/worker.py'))
                self.assertIn('VERSION = ', read('forge/protocol.py'))
        self.assertNotIn(version, (b.ROOT / 'apps' / app / 'compose.yaml').read_text())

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
                    channel = b.BETA if status == 201 else b.STABLE
                    b.upload(*args, channel)
                    path = f'/api/packages/lab/generic/resonance-forge-{channel.name}/{channel.name}-{REV}/file.zip'
                    self.assertEqual(put.request.call_args.args[:3], ('PUT', path, b'zip'))
                    get.request.assert_called_once_with('GET', path)
                else:
                    with self.assertRaises(RuntimeError):
                        b.upload(*args)

    def test_tip_and_protection(self):
        with patch('beta.http.client.HTTPSConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            for channel in (b.BETA, b.STABLE):
                for protected, tip, branch in [(False, REV, channel.branch), (True, OLD, channel.branch),
                                               (True, REV, 'other'), (True, REV, channel.branch)]:
                    response.read.return_value = json.dumps(dict(name=branch, protected=protected,
                                                                  commit={'id': tip}))
                    if protected and tip == REV and branch == channel.branch:
                        b.current(HOST, REPO, REV, channel)
                        self.assertEqual(conn.return_value.request.call_args.args[:2],
                                         ('GET', f'/api/v1/repos/{REPO}/branches/{branch}'))
                    else:
                        with self.assertRaises(RuntimeError):
                            b.current(HOST, REPO, REV, channel)


class Publication(unittest.TestCase):
    def setUp(self):
        out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch('beta.OUT', out))
        self.refs = [f'{HOST}/lab/forge-{part}:beta-{REV}' for part in ['controller', 'training']]
        self.packages = {'forge': ([(None, None, ref) for ref in self.refs], {'x.zip': b'ok'})}
        self.dest = out / 'beta' / 'forge'
        self.dest.mkdir(parents=True)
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

    def test_main_pair_switches_latest_only(self):
        refs = [r.replace(':beta-', ':stable-') for r in self.refs]
        dest = b.OUT / 'stable' / 'forge'
        dest.mkdir(parents=True)
        (dest / 'x.zip').write_bytes(b'ok')
        (dest / 'checked.json').write_text(json.dumps({'revision': REV, 'images': dict.fromkeys(refs, IID)}))
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            b.publish(self.packages, REV, HOST, REPO, 'bot', 'fake', '', b.STABLE)
        self.calls.push_images.assert_not_called()
        packages = {'forge': ([(None, None, ref) for ref in refs], {'x.zip': b'ok'})}
        b.publish(packages, REV, HOST, REPO, 'bot', 'fake', '', b.STABLE)
        self.calls.put_beta.assert_not_called()
        self.assertEqual([c.args[1:3] for c in self.calls.put_alias.call_args_list],
                         [('lab/forge-controller', 'latest'), ('lab/forge-training', 'latest')])
        self.assertEqual([c.args[-1] for c in self.calls.current.call_args_list], [b.STABLE, b.STABLE])
        self.assertEqual(self.calls.upload.call_args.args[-1], b.STABLE)

    def test_incomplete_verified_pair(self):
        self.calls.push_images.return_value.pop()
        with self.assertRaisesRegex(RuntimeError, 'verified image set'):
            self.publish()
        self.calls.upload.assert_not_called()
        self.calls.put_beta.assert_not_called()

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


class MainAlias(unittest.TestCase):
    def setUp(self):
        self.objects = {}
        self.names = ['lab/forge-controller', 'lab/forge-training']
        self.digest = self.store({'build': REV})
        self.pins = [f'{HOST}/{name}@{self.digest}' for name in self.names]
        self.tags = {}
        self.guard = Mock()
        self.enterContext(patch('registry.authorize', return_value='short'))
        self.enterContext(patch('registry.manifest_bytes', side_effect=lambda h, n, d, t: self.objects.get(d)))
        self.enterContext(patch('registry.manifest', side_effect=lambda h, n, tag, t: self.tags.get((n, tag))))
        self.public = self.enterContext(patch('beta.public_get', return_value=[]))
        self.config = self.enterContext(patch('registry.get'))
        self.git = self.enterContext(patch('beta.git'))
        self.put = self.enterContext(patch('registry.put_alias', side_effect=self.write_alias))
        self.beta = self.enterContext(patch('registry.put_beta'))

    def store(self, obj):
        data = json.dumps(obj).encode()
        digest = 'sha256:' + sha256(data).hexdigest()
        self.objects[digest] = data
        return digest

    def write_alias(self, host, name, alias, bearer, data):
        self.assertEqual((host, alias, data), (HOST, 'latest', self.objects[self.digest]))
        self.tags[name, alias] = self.digest

    def promote(self):
        b.promote(HOST, 'bot', 'fake', self.pins, self.guard, b.STABLE, REV, REPO)
        self.beta.assert_not_called()

    def previous(self, revision=OLD, index=True):
        config = self.store({'config': {'Labels': {'org.opencontainers.image.revision': revision}}})
        self.config.return_value = 200, self.objects[config]
        manifest = self.store({'config': {'digest': config}})
        if index:
            manifest = self.store({'manifests': [
                {'platform': {'os': 'unknown', 'architecture': 'unknown'}, 'digest': IID},
                {'platform': {'os': 'linux', 'architecture': 'amd64'}, 'digest': manifest}]})
        name = self.names[1]
        self.tags[name, 'latest'] = self.tags[name, 'stable-' + revision] = manifest
        return config

    def test_transition_from_published_numbered_release(self):
        body = 'notes\n## Verified images\n' + '\n'.join(f'- `{HOST}/{name}@{IID}`' for name in self.names)
        page = [dict(tag_name='forge/v1.2.3', draft=False, prerelease=False, body=body)]
        self.public.side_effect = [page, []]
        for name in self.names:
            self.tags[name, 'latest'] = IID
        self.promote()
        self.assertEqual(self.public.call_args.args, (HOST, REPO, 'releases?page=2&limit=50'))
        self.config.assert_not_called()
        self.assertEqual(self.put.call_count, 2)
        self.promote()  # Already promoted: no additional writes or release lookups.
        self.assertEqual(self.put.call_count, 2)

    def test_previous_index_verified_by_label_immutable_tag_and_ancestry(self):
        config = self.previous()
        self.promote()
        self.config.assert_called_once_with(HOST, f'/v2/{self.names[1]}/blobs/{config}', 'Bearer short')
        self.git.assert_called_once_with('merge-base', '--is-ancestor', OLD, REV)
        self.guard.assert_called_once()
        self.assertEqual(self.put.call_count, 2)

    def test_unknown_second_alias_blocks_entire_pair(self):
        self.previous(index=False)
        self.tags[self.names[1], 'stable-' + OLD] = IID
        with self.assertRaisesRegex(RuntimeError, 'Unrecognized'):
            self.promote()
        self.git.assert_not_called()
        self.guard.assert_not_called()
        self.put.assert_not_called()

    def test_untrusted_revision_and_config(self):
        for revision in ['f' * 40, '--help', '0' * 64, REV]:
            self.previous(revision)
            with self.assertRaisesRegex(RuntimeError, 'Unrecognized'):
                self.promote()
        self.previous()
        self.config.return_value = 200, b'{}'
        with self.assertRaisesRegex(RuntimeError, 'Config digest'):
            self.promote()
        self.git.assert_not_called()
        self.put.assert_not_called()

    def test_non_ancestor_blocks_all_writes(self):
        self.previous(index=False)
        self.git.side_effect = RuntimeError('not ancestor')
        with self.assertRaisesRegex(RuntimeError, 'not ancestor'):
            self.promote()
        self.put.assert_not_called()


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
