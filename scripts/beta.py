"""Protected branch builds. Never create Git tags, releases or numbered images."""
import argparse
import base64
from dataclasses import dataclass
from hashlib import sha256
import http.client
import json
import os
import re
import subprocess

import bundle
import floating
import registry
from images import IMAGES, ROOT
from release import DIGEST, check, git, prepare, push_images


@dataclass(frozen=True)
class Channel:
    branch: str
    name: str
    alias: str
    switch: str


BETA = Channel('develop', 'beta', 'beta', 'PUBLISH_DEVELOP_IMAGES')
STABLE = Channel('main', 'stable', 'latest', 'PUBLISH_MAIN_IMAGES')
CHANNELS = {'refs/heads/' + c.branch: c for c in (BETA, STABLE)}
BRANCH = 'refs/heads/develop'  # Original beta ref.
SHA = r'[0-9a-f]{64}'
OUT = ROOT / 'artifacts'
SHARED = {'LICENSE', 'LICENSE-CC-BY-SA-4.0', 'LICENSING.md', '.gitea/workflows/beta.yml',
          'scripts/beta.py', 'scripts/bundle.py', 'scripts/images.py', 'scripts/registry.py',
          'scripts/release.py', 'scripts/floating.py', 'scripts/rehearse', 'scripts/release-tools'}
SUPERVISED = {'scripts/pilot-ci', 'docs/pilot-deployment.md', 'docs/notebook-maintenance.md'}


def affected(paths):
    if any(p in SHARED or p.startswith('contracts/') for p in paths):
        return list(IMAGES)
    return [app for app in IMAGES
            if (app == 'observatory' and SUPERVISED.intersection(paths)) or
            any(p.startswith(f'apps/{app}/') for p in paths)]


def selection(env, revision):
    check(env['BETA_REF'] in CHANNELS and re.fullmatch(SHA, revision) and
          revision == env['BETA_SHA'] and revision != '0' * 64, 'Wrong branch checkout')
    if env['BETA_EVENT'] == 'workflow_dispatch':
        app = env['BETA_COMPONENT']
        check(app in IMAGES or app == 'all', 'Unknown component')
        check(env['BETA_ACTION'] in ('rehearse', 'publish'), 'Unknown operation')
        return list(IMAGES) if app == 'all' else [app]
    check(env['BETA_EVENT'] == 'push', 'Not a branch push')
    before = env['BETA_BEFORE']
    check(re.fullmatch(SHA, before), 'Missing push base')
    if before == '0' * 64:
        return list(IMAGES)
    git('merge-base', '--is-ancestor', before, revision)
    # Include both sides of renames, including moves between components.
    paths = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames', '-z',
                                     before, revision, '--'], cwd=ROOT)
    return affected(os.fsdecode(paths).split('\0'))


def standalone(entries, app, images, channel):
    primary = images[0][2]
    # Even plain `compose up` must not reuse or rebuild a numbered local tag.
    compose = entries['compose.yaml'][1].decode()
    compose, count = re.subn(r'^    image: ' + re.escape(IMAGES[app][0][0]) + r':[0-9.]+$',
                             '    image: ' + primary, compose, flags=re.M)
    check(count == 1 and compose.count('    build: .\n') == 1, 'Unexpected Compose layout')
    entries['compose.yaml'] = (0o100644, compose.replace('    build: .\n', '').encode())
    # Use distinct sample paths and ports for each channel and numbered releases.
    example = 'env.example' if app == 'forge' else '.env.example'
    settings = entries[example][1].decode()
    port_key = 'FORGE_PORT' if app == 'forge' else 'WEB_PORT'
    port = {'forge': 18767, 'distillery': 18766}[app] + (10000 if channel == STABLE else 0)
    root = f'/mnt/cache/appdata/{app}-{channel.name}'
    defaults = {port_key: port, 'DATA_PATH': root + '/data'}
    if app != 'forge':
        defaults['CONFIG_PATH'] = root + '/config'
    for key, value in defaults.items():
        settings, count = re.subn(rf'^{key}=.*$', f'{key}={value}', settings, flags=re.M)
        check(count == 1, f'Missing or ambiguous channel setting: {key}')
    entries[example] = (0o100644, settings.encode())
    if app == 'forge':
        check('forge/training_image.py' in entries, 'Missing worker image configuration')
        entries['forge/training_image.py'] = (0o100644, f'TRAINING_IMAGE = {images[1][2]!r}\n'.encode())


def package(app, revision, host, owner, channel=BETA):
    version = f'{channel.name}-{revision}'
    images = [(ROOT / 'apps' / app, dockerfile, f'{host}/{owner}/{name}:{version}')
              for name, dockerfile in IMAGES[app]]
    entries = bundle.files(app)
    primary = images[0][2]
    if app == 'observatory':
        bundle.supervised(entries, primary, revision, channel.name)
    else:
        standalone(entries, app, images, channel)
    note = (f'{channel.branch} branch build, not a numbered release. Start with README.md.\n'
            'Use fresh storage. Restore matching data and build together.\n'
            f'Revision: {revision}\n' + ''.join(f'{ref}\n' for _, _, ref in images))
    entries[channel.name.upper() + '.txt'] = (0o100644, note.encode())
    return images, bundle.archive_bundle(app, version, primary, entries)


def public_get(host, repo, path):
    conn = http.client.HTTPSConnection(host, timeout=30)
    try:
        conn.request('GET', f'/api/v1/repos/{repo}/{path}', headers={'Cache-Control': 'no-cache'})
        response = conn.getresponse()
        check(response.status == 200, f'Cannot verify {path}: HTTP {response.status}')
        return json.loads(response.read())
    finally:
        conn.close()


def current(host, repo, revision, channel=BETA):
    branch = public_get(host, repo, 'branches/' + channel.branch)
    check(branch['name'] == channel.branch and branch['protected'] is True and
          branch['commit']['id'] == revision, 'Unprotected or superseded branch build')


def upload(host, owner, user, token, app, revision, assets, channel=BETA):
    auth = base64.b64encode(f'{user}:{token}'.encode()).decode()
    prefix = f'/api/packages/{owner}/generic/resonance-{app}-{channel.name}/{channel.name}-{revision}/'
    for name, payload in assets.items():
        path = prefix + name
        conn = http.client.HTTPSConnection(host, timeout=60)
        try:
            conn.request('PUT', path, payload, {'Authorization': 'Basic ' + auth,
                                                'Content-Type': 'application/octet-stream'})
            status = conn.getresponse().status
            check(status in (201, 409), f'Package upload failed: HTTP {status}')
        finally:
            conn.close()
        # A retry may find an existing file. Never delete or replace it.
        conn = http.client.HTTPSConnection(host, timeout=60)
        try:
            conn.request('GET', path)
            response = conn.getresponse()
            check(response.status == 200 and response.read(len(payload) + 1) == payload,
                  f'Public package mismatch: {name}')
        finally:
            conn.close()
        print('Verified', 'https://' + host + path, flush=True)


@dataclass
class PublicReleases:
    """Read public release pins without granting the publisher a release token."""
    host: str
    repo: str

    def request(self, method, path):
        check(method == 'GET', 'Read-only release history')
        return public_get(self.host, self.repo, 'releases' + path)


def verified_manifest(host, name, digest, bearer):
    check(re.fullmatch(DIGEST, digest), 'Invalid manifest digest')
    data = registry.manifest_bytes(host, name, digest, bearer)
    check(data and 'sha256:' + sha256(data).hexdigest() == digest, 'Manifest digest mismatch')
    return data


def previous_main(host, name, digest, bearer, revision):
    # The release runner builds linux/amd64. BuildKit may wrap it and its
    # attestations in an index. Verify each link before trusting the label.
    manifest = json.loads(verified_manifest(host, name, digest, bearer))
    if 'manifests' in manifest:
        images = [m for m in manifest['manifests'] if m.get('platform', {}).get('os') == 'linux'
                  and m['platform'].get('architecture') == 'amd64']
        check(len(images) == 1, 'Ambiguous previous main image')
        manifest = json.loads(verified_manifest(host, name, images[0]['digest'], bearer))
    config = manifest.get('config', {}).get('digest', '')
    check(re.fullmatch(DIGEST, config), 'Invalid config digest')
    status, data = registry.get(host, f'/v2/{name}/blobs/{config}', 'Bearer ' + bearer)
    check(status == 200 and 'sha256:' + sha256(data).hexdigest() == config, 'Config digest mismatch')
    labels = json.loads(data).get('config', {}).get('Labels') or {}
    old = labels.get('org.opencontainers.image.revision', '')
    check(isinstance(old, str) and re.fullmatch(SHA, old) and old != '0' * 64 and old != revision and
          registry.manifest(host, name, 'stable-' + old, bearer) == digest,
          f'Unrecognized floating tag: {name}:latest')
    git('merge-base', '--is-ancestor', old, revision)


def promote(host, user, token, pins, guard, channel=BETA, revision=None, repo=None):
    # Snapshot every manifest before moving any alias. Serialize publishers externally.
    pending = []
    history = {}
    for pin in pins:
        ref, digest = pin.split('@')
        name = ref.split('/', 1)[1]
        bearer = registry.authorize(host, name, user, token)
        data = verified_manifest(host, name, digest, bearer)
        old = registry.manifest(host, name, channel.alias, bearer)
        if channel == STABLE and old and old != digest:
            image = name.split('/')[1]
            app = next(a for a, images in IMAGES.items() if image in dict(images))
            if app not in history:
                history[app] = floating.stable_releases(PublicReleases(host, repo), app)
            previous = f'- `{host}/{name}@{old}`'
            if not any(previous in lines for lines in history[app].values()):
                previous_main(host, name, old, bearer, revision)
        pending.append((name, digest, old, bearer, data))
    guard()
    for name, digest, old, bearer, data in pending:
        if old != digest:
            check(registry.manifest(host, name, channel.alias, bearer) == old, 'Concurrent alias change')
            if channel == BETA:
                registry.put_beta(host, name, bearer, data)
            else:
                registry.put_alias(host, name, 'latest', bearer, data)
        check(registry.manifest(host, name, channel.alias, bearer) == digest, 'Alias verification failed')
        print('Verified', name + ':' + channel.alias, digest, flush=True)


def publish(packages, revision, host, repo, user, token, internal, channel=BETA):
    owner = repo.split('/')[0]
    ids = {}
    for app, (images, assets) in packages.items():
        dest = OUT / channel.name / app
        receipt = json.loads((dest / 'checked.json').read_text())
        built = receipt['images']
        expected = [f'{host}/{owner}/{name}:{channel.name}-{revision}' for name, _ in IMAGES[app]]
        check(receipt['revision'] == revision and list(built) == expected == [r for _, _, r in images] and
              all(re.fullmatch(DIGEST, i) for i in built.values()), 'Invalid channel build receipt')
        check(all((dest / n).read_bytes() == data for n, data in assets.items()),
              'Channel bundle changed after smoke test')
        ids.update(built)

    def guard():
        current(host, repo, revision, channel)

    guard()
    existing = {}
    for ref in ids:
        name, version = ref.split('/', 1)[1].split(':')
        bearer = registry.authorize(host, name, user, token)
        digest = registry.manifest(host, name, version, bearer)
        if digest:
            existing[ref] = digest  # push_images pulls, verifies revision and re-smokes on retry.
    pins = push_images(host, user, token, ids, internal, existing, revision)
    check([pin.split('@')[0] for pin in pins] == [ref.rsplit(':', 1)[0] for ref in ids],
          'Unexpected verified image set')
    for app, (_, assets) in packages.items():
        upload(host, owner, user, token, app, revision, assets, channel)
    promote(host, user, token, pins, guard, channel, revision, repo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['select', 'prepare', 'publish'])
    mode = parser.parse_args().mode
    env = os.environ
    user, token = env.pop('REGISTRY_USER', ''), env.pop('REGISTRY_TOKEN', '')
    revision = git('rev-parse', '--verify', 'HEAD')
    apps = selection(env, revision)
    channel = CHANNELS[env['BETA_REF']]
    requested = env['BETA_EVENT'] == 'push' or env['BETA_ACTION'] == 'publish'
    if requested:
        check(env.get(channel.switch) == 'true', f'{channel.switch} is disabled')
    if mode == 'select':
        print(' '.join(apps))
        return
    check(apps and not git('status', '--porcelain', '--untracked-files=no'),
          'Expected selected components and clean checkout')
    host, repo = env['REGISTRY'], env['REPO']
    check(re.fullmatch(r'[a-z0-9][a-z0-9.-]*(?::[0-9]+)?', host) and
          env['SERVER_URL'].rstrip('/') == 'https://' + host and
          re.fullmatch(r'[a-z0-9]+(?:[._-][a-z0-9]+)*/resonance', repo), 'Invalid channel origin')
    packages = {app: package(app, revision, host, repo.split('/')[0], channel) for app in apps}
    if mode == 'prepare':
        for app, (images, assets) in packages.items():
            prepare(app, images, assets, OUT / channel.name / app, revision, rehearsal=False)
        return
    check(requested and user and token, 'Publishing not requested or missing credentials')
    publish(packages, revision, host, repo, user, token, env.get('REGISTRY_INTERNAL_HOST', ''), channel)


if __name__ == '__main__':
    main()
