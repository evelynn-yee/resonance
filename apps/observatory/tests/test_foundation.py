"""Notebook web boundary, plus the real HTTP fixture used by identity tests."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi.testclient import TestClient

from observatory import VERSION, main, spaces
from observatory.storage import Store

ROOT = Path(__file__).resolve().parents[1]


class Foundation:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config, self.data = self.root / "settings", self.root / "storage"
        self.start()

    def start(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, OBSERVATORY_PASSWORD="testing-only-locally",
                   OBSERVATORY_CONFIG=str(self.config), OBSERVATORY_DATA=str(self.data))
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "observatory.main:app",
                                 "--host", "127.0.0.1", "--port", str(port),
                                 "--no-access-log", "--log-level", "critical"],
                                cwd=ROOT, env=env)
        self.proc = proc
        self.addCleanup(self.stop, proc)
        for _ in range(150):
            if proc.poll() is not None:
                self.fail("Server exited during startup")
            try:
                if self.request("/health/ready")["status"] == "ready":
                    return
            except URLError:
                time.sleep(.05)
        self.fail("Server did not become ready")

    def stop(self, proc):
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)

    def request(self, path, method="GET", body=None, code=200, header=True):
        headers = {"X-Observatory": "1"} if header else {}
        import base64
        headers["Authorization"]="Basic "+base64.b64encode(b'owner:testing-only-locally').decode()
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        req = Request(self.url + path, method=method, data=body, headers=headers)
        try:
            response = urlopen(req, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            self.assertEqual(response.status, code, path)
            if response.headers.get_content_type() == "application/json":
                return json.load(response)
            return response.read().decode()


class NotebookWeb(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = Store(self.root / 'config', self.root / 'data')
        self.auth = ('owner', 'synthetic-owner-password')

    def app(self, password=None):
        with patch.dict(os.environ, OBSERVATORY_PASSWORD=password or self.auth[1], clear=True):
            return main.create_app(self.store.config, self.store.data)

    def test_short_password_does_not_initialize_storage(self):
        with self.assertRaisesRegex(RuntimeError, 'OBSERVATORY_PASSWORD'), TestClient(self.app('short')):
            self.fail('Weak password accepted')
        self.assertFalse(self.store.db.exists())

    def test_owner_only_notebook_home_and_model_setup(self):
        with TestClient(self.app(), follow_redirects=False) as client:
            for path in ('/', '/notebook', '/model-setup', '/static/notebook.js', '/api/v1/status',
                         '/api/v1/spaces', '/openapi.json'):
                denied = client.get(path)
                self.assertEqual(denied.status_code, 401, path)
                self.assertIn('Basic', denied.headers['www-authenticate'])
            self.assertEqual(client.post('/api/v1/intake', headers={'Authorization': 'Bearer synthetic'}).status_code, 401)
            client.auth = self.auth
            home = client.get('/')
            self.assertEqual(home.status_code, 200)
            self.assertEqual(home.content, client.get('/notebook').content)
            self.assertIn('/static/notebook.js', home.text)
            self.assertIn("frame-ancestors 'none'", home.headers['content-security-policy'])
            self.assertEqual(home.headers['cache-control'], 'no-store')
            self.assertEqual(home.headers['x-content-type-options'], 'nosniff')
            setup = client.get('/model-setup')
            self.assertEqual(setup.status_code, 200)
            self.assertIn("connect-src 'none'", setup.headers['content-security-policy'])
            self.assertEqual(client.get('/api/v1/status').json(), {'version': VERSION, 'schema_version': 22})
            for path in ('dashboard.js', 'operator.js'):
                self.assertEqual(client.get('/static/' + path).status_code, 404)
            for path in ('jobs', 'records', 'examples', 'settings', 'checks', 'intake', 'workspace',
                         'draft', 'models', 'validate', 'activate', 'rollback/id', 'queue/resume',
                         'profiles/id', 'bench', 'review/id', 'retry/id', 'inbox'):
                self.assertEqual(client.get('/api/v1/' + path).status_code, 404, path)

    def test_notebook_survives_reopen(self):
        with TestClient(self.app()) as client:
            client.auth = self.auth
            path = '/api/v1/spaces'
            self.assertEqual(client.post(path, json={'agent': 'kite'}).status_code, 403)
            client.headers['X-Observatory'] = '1'
            invalid = client.post(path, json={'agent': 'kite', 'unknown': 'CANARY'})
            self.assertEqual(invalid.status_code, 422)
            self.assertNotIn('CANARY', invalid.text)
            created = client.post(path, json={'agent': 'kite'}).json()
            self.assertEqual(created['agent'], 'kite')
        with TestClient(self.app()) as client:
            self.assertEqual(client.get(path, auth=self.auth, headers={'X-Observatory': '1'}).json(), [created])
        self.assertFalse((self.store.config / 'settings.json').exists())
        with self.store.connection() as db:
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 22)

    def test_health_reports_missing_data_without_replacing_it(self):
        with TestClient(self.app()) as client:
            self.assertEqual(client.get('/health/ready').json(), {'status': 'ready'})
            self.store.db.rename(self.store.data / 'moved.db')
            self.assertEqual(client.get('/health/ready').status_code, 503)
            self.assertEqual(client.get('/health/live').json(), {'status': 'alive'})
        with self.assertRaises(RuntimeError):
            self.store.start()
        self.assertFalse(self.store.db.exists())

    def test_ready_checks_registered_spaces_and_live_stays_available(self):
        with TestClient(self.app()) as client:
            sid = spaces.create(self.store, 'kite')['id']
            child = spaces.lookup(self.store, sid)
            self.assertEqual(client.get('/health/ready').status_code, 200)
            with child.connection() as db:
                db.execute('DROP TRIGGER immutable_receipt')
            self.assertEqual(client.get('/health/ready').status_code, 503)
            self.assertEqual(client.get('/health/live').status_code, 200)

    def test_overlapping_mounts(self):
        with self.assertRaises(ValueError):
            Store(self.root, self.root / 'nested').start()
