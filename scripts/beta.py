"""Development-only builds. Never create a Git tag, release or stable image alias."""
import argparse
import base64
from hashlib import sha256
import http.client
import json
import os
import re
import subprocess

import bundle
import registry
from images import IMAGES, ROOT
from release import DIGEST, check, git, prepare, push_images

BRANCH = 'refs/heads/development'
SHA = r'[0-9a-f]{64}'
OUT = ROOT / 'artifacts' / 'beta'
SHARED = {'LICENSE', 'LICENSE-CC-BY-SA-4.0', 'LICENSING.md', '.gitea/workflows/beta.yml',
          'scripts/beta.py', 'scripts/bundle.py', 'scripts/images.py', 'scripts/registry.py',
          'scripts/release.py', 'scripts/rehearse', 'scripts/release-tools'}


def affected(paths):
    if any(p in SHARED or p.startswith('contracts/') for p in paths):
        return list(IMAGES)
    return [app for app in IMAGES if any(p.startswith(f'apps/{app}/') for p in paths)]


def selection(env, revision):
    check(env['BETA_REF'] == BRANCH and re.fullmatch(SHA, revision) and
          revision == env['BETA_SHA'] and revision != '0' * 64, 'Wrong development checkout')
    if env['BETA_EVENT'] == 'workflow_dispatch':
        app = env['BETA_COMPONENT']
        check(app in IMAGES or app == 'all', 'Unknown beta component')
        check(env['BETA_ACTION'] in ('rehearse', 'publish'), 'Unknown beta action')
        return list(IMAGES) if app == 'all' else [app]
    check(env['BETA_EVENT'] == 'push', 'Not a development push')
    before = env['BETA_BEFORE']
    check(re.fullmatch(SHA, before), 'Missing push base')
    if before == '0' * 64:
        return list(IMAGES)
    git('merge-base', '--is-ancestor', before, revision)
    # Include both sides of renames, including moves between components.
    paths = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames', '-z',
                                     before, revision, '--'], cwd=ROOT)
    return affected(os.fsdecode(paths).split('\0'))


def package(app, revision, host, owner):
    version = 'beta-' + revision
    images = [(ROOT / 'apps' / app, dockerfile, f'{host}/{owner}/{name}:{version}')
              for name, dockerfile in IMAGES[app]]
    entries = bundle.files(app)
    primary = images[0][2]
    # Even plain `compose up` must not reuse or rebuild a stable local tag.
    compose = entries['compose.yaml'][1].decode()
    compose, count = re.subn(r'^    image: ' + re.escape(IMAGES[app][0][0]) + r':[0-9.]+$',
                             '    image: ' + primary, compose, flags=re.M)
    check(count == 1 and compose.count('    build: .\n') == 1, 'Unexpected Compose layout')
    entries['compose.yaml'] = (0o100644, compose.replace('    build: .\n', '').encode())
    # Users commonly copy this file straight to .env. Don't suggest stable mounts.
    example = 'env.example' if app == 'forge' else '.env.example'
    settings = entries[example][1].decode()
    port_key = 'FORGE_PORT' if app == 'forge' else 'WEB_PORT'
    ports = {'observatory': 18765, 'distillery': 18766, 'forge': 18767}
    defaults = {port_key: ports[app], 'DATA_PATH': f'/mnt/cache/appdata/{app}-beta/data'}
    if app != 'forge':
        defaults['CONFIG_PATH'] = f'/mnt/cache/appdata/{app}-beta/config'
    for key, value in defaults.items():
        settings, count = re.subn(rf'^{key}=.*$', f'{key}={value}', settings, flags=re.M)
        check(count == 1, f'Missing or ambiguous beta setting: {key}')
    entries[example] = (0o100644, settings.encode())
    if app == 'forge':
        check('forge/training_image.py' in entries, 'Missing worker image configuration')
        entries['forge/training_image.py'] = (0o100644, f'TRAINING_IMAGE = {images[1][2]!r}\n'.encode())
    note = ('Development beta, not a stable release. Use separate data paths and ports.\n'
            'Do not reuse live mounts. Restore matching data and build together.\n'
            f'Revision: {revision}\n' + ''.join(f'{ref}\n' for _, _, ref in images))
    entries['BETA.txt'] = (0o100644, note.encode())
    return images, bundle.archive_bundle(app, version, primary, entries)


def current(host, repo, revision):
    conn = http.client.HTTPSConnection(host, timeout=30)
    try:
        conn.request('GET', f'/api/v1/repos/{repo}/branches/development',
                     headers={'Cache-Control': 'no-cache'})
        response = conn.getresponse()
        check(response.status == 200, 'Cannot confirm development tip')
        branch = json.loads(response.read())
        check(branch['name'] == 'development' and branch['protected'] is True and
              branch['commit']['id'] == revision, 'Unprotected or superseded development build')
    finally:
        conn.close()


def upload(host, owner, user, token, app, revision, assets):
    auth = base64.b64encode(f'{user}:{token}'.encode()).decode()
    prefix = f'/api/packages/{owner}/generic/resonance-{app}-beta/beta-{revision}/'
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


def promote(host, user, token, pins, guard):
    # Snapshot every manifest before moving any alias. Serialize release jobs on the runner.
    pending = []
    for pin in pins:
        ref, digest = pin.split('@')
        name = ref.split('/', 1)[1]
        bearer = registry.authorize(host, name, user, token)
        data = registry.manifest_bytes(host, name, digest, bearer)
        check(data and 'sha256:' + sha256(data).hexdigest() == digest, 'Beta digest mismatch')
        old = registry.manifest(host, name, 'beta', bearer)
        pending.append((name, digest, old, bearer, data))
    guard()
    for name, digest, old, bearer, data in pending:
        if old != digest:
            check(registry.manifest(host, name, 'beta', bearer) == old, 'Concurrent beta change')
            registry.put_beta(host, name, bearer, data)
        check(registry.manifest(host, name, 'beta', bearer) == digest, 'Beta verification failed')
        print('Verified', name + ':beta', digest, flush=True)


def publish(packages, revision, host, repo, user, token, internal):
    owner = repo.split('/')[0]
    ids = {}
    for app, (images, assets) in packages.items():
        dest = OUT / app
        receipt = json.loads((dest / 'checked.json').read_text())
        built = receipt['images']
        check(receipt['revision'] == revision and list(built) == [r for _, _, r in images] and
              all(re.fullmatch(DIGEST, i) for i in built.values()), 'Invalid beta build receipt')
        check(all((dest / n).read_bytes() == data for n, data in assets.items()),
              'Beta bundle changed after smoke test')
        ids.update(built)

    def guard():
        current(host, repo, revision)

    guard()
    existing = {}
    for ref in ids:
        name, version = ref.split('/', 1)[1].split(':')
        bearer = registry.authorize(host, name, user, token)
        digest = registry.manifest(host, name, version, bearer)
        if digest:
            existing[ref] = digest  # push_images pulls, verifies revision and re-smokes on retry.
    pins = push_images(host, user, token, ids, internal, existing, revision)
    for app, (_, assets) in packages.items():
        upload(host, owner, user, token, app, revision, assets)
    promote(host, user, token, pins, guard)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['select', 'prepare', 'publish'])
    mode = parser.parse_args().mode
    env = os.environ
    user, token = env.pop('REGISTRY_USER', ''), env.pop('REGISTRY_TOKEN', '')
    revision = git('rev-parse', '--verify', 'HEAD')
    apps = selection(env, revision)
    if mode == 'select':
        print(' '.join(apps))
        return
    check(apps and not git('status', '--porcelain', '--untracked-files=no'),
          'Expected selected components and clean checkout')
    host, repo = env['REGISTRY'], env['REPO']
    check(re.fullmatch(r'[a-z0-9][a-z0-9.-]*(?::[0-9]+)?', host) and
          env['SERVER_URL'].rstrip('/') == 'https://' + host and
          re.fullmatch(r'[a-z0-9]+(?:[._-][a-z0-9]+)*/resonance', repo), 'Invalid beta origin')
    packages = {app: package(app, revision, host, repo.split('/')[0]) for app in apps}
    if mode == 'prepare':
        for app, (images, assets) in packages.items():
            prepare(app, images, assets, OUT / app, revision, rehearsal=False)
        return
    check(env.get('PUBLISH_BETAS') == 'true' and user and token and
          (env['BETA_EVENT'] == 'push' or env['BETA_ACTION'] == 'publish'),
          'Beta publishing disabled or not requested')
    publish(packages, revision, host, repo, user, token, env.get('REGISTRY_INTERNAL_HOST', ''))


if __name__ == '__main__':
    main()
