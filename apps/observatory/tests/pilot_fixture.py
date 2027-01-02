"""Synthetic fixture I/O shared by the local tests and the isolated Docker probe."""
import secrets

import httpx

REVISION = 'a'*64


def save(path, value):
    path.write_text(value+'\n')
    path.chmod(0o600)


class PilotIO:
    def install(self, name):
        root = self.tmp/name
        root.mkdir(mode=0o700)
        save(root/'REVISION', REVISION)
        for folder in ('config', 'data', 'keys', 'sockets'):
            (root/folder).mkdir(mode=0o700)
        from observatory.model_routes import AREAS
        for role in ('web', 'reader', 'writer'):
            save(root/'keys'/role, secrets.token_hex(32))
        for area in AREAS:
            save(root/'keys'/('model-'+area), 'llama/fixture\n'+secrets.token_hex(32))
        return root

    def path(self, role):
        return self.root/'sockets'/role/'pilot.sock'

    def token(self, role):
        return (self.root/'keys'/role).read_text().strip()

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
