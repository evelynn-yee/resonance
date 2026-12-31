"""Synthetic fixture I/O shared by the local tests and the isolated Docker probe."""
import json
import os
import secrets

import httpx

REVISION = 'a'*64


def save(path, value):
    path.write_text(value+'\n')
    path.chmod(0o600)


def arrange(root, uid, gid):
    (root/'keys').mkdir(mode=0o700)
    (root/'sockets').mkdir(mode=0o700)
    for role in ('web', 'reader', 'writer', 'worker'):
        (root/role/'credential').rename(root/'keys'/role)
        (root/role/'private').rename(root/'sockets'/role)
    (root/'worker/profile.json').rename(root/'profile.json')
    if os.getuid() == 0:
        for path in root.rglob('*'):
            os.chown(path, uid, gid)


class PilotIO:
    def install(self, name):
        root = self.tmp/name
        root.mkdir()
        save(root/'REVISION', REVISION)
        for folder in ('config', 'data'):
            (root/folder).mkdir(mode=0o700)
        for role in ('web', 'reader', 'writer', 'worker'):
            (root/role/'private').mkdir(mode=0o700, parents=True)
            save(root/role/'credential', secrets.token_hex(32))
        save(root/'worker/profile.json', json.dumps(dict(url='http://pilot-model:8080', model='fixture')))
        return root

    def request(self, role, path, body=None, *, status=200, key=None):
        transport = httpx.HTTPTransport(uds=str(self.path(role)))
        with httpx.Client(transport=transport, base_url='http://localhost', trust_env=False) as client:
            token = self.token(key or role)
            if role == 'web':
                client.auth = ('owner', token)
                client.headers['X-Observatory'] = '1'
            else:
                client.headers['Authorization'] = 'Bearer '+token
            r = client.get(path) if body is None else client.post(path, json=body)
            self.assertEqual(r.status_code, status, path)
            return r.json() if status == 200 else None
