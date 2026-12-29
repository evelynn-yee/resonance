"""Real HTTP/process tests; no model, Docker daemon or extra dependencies."""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from observatory.storage import Store

ROOT = Path(__file__).resolve().parents[1]


class Foundation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config, self.data = self.root / "settings", self.root / "storage"
        self.settings = self.config / "settings.json"
        self.db = self.data / "asterkeep.db"
        self.start()

    def start(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, OBSERVATORY_PASSWORD="testing-only-locally", OBSERVATORY_INGEST="testing-credential-not-for-deployment", LLAMA_ORIGIN="", OBSERVATORY_CONFIG=str(self.config), OBSERVATORY_DATA=str(self.data))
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
        headers = {("X-Asterkeep" if header == "legacy" else "X-Observatory"): "1"} if header else {}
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

    def test_rebrand(self):
        self.assertIn("Observatory", self.request("/"))
        self.assertEqual(self.db.name, "asterkeep.db")
        self.assertTrue(self.db.exists())
        self.request("/api/v1/examples", "POST", header="legacy", code=202)

    def test_first_run(self):
        self.assertEqual(self.request("/health/live")["status"], "alive")
        self.assertEqual(self.request("/api/v1/status")["checks"], 0)
        self.assertIn("Mock only", self.request("/"))
        self.assertTrue(self.settings.is_file() and self.db.is_file())
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 16)
        db.close()

    def test_process_recreation(self):
        self.request("/api/v1/settings", "PUT", {"instance_name": "Polaris 🌙"})
        token = self.request("/api/v1/checks", "POST", code=201)["token"]
        self.stop(self.proc)
        self.start()
        state = self.request("/api/v1/status")
        self.assertEqual(state["instance_name"], "Polaris 🌙")
        self.assertEqual(state["recent"][0]["token"], token)
        self.assertTrue(state["recent"][0]["output"]["seed"])
        self.assertIsNone(state["profile"])

    def test_invalid_input(self):
        for bad in (" ", 5, "z" * 49):
            self.request("/api/v1/settings", "PUT", {"instance_name": bad}, 422)
        self.request("/api/v1/settings", "PUT", {"instance_name": "X", "model": "Y"}, 422)
        self.request("/api/v1/checks", "POST", {"candidate": "not allowed"}, 400)
        self.request("/api/v1/checks", "POST", code=403, header=False)
        self.assertEqual(self.request("/api/v1/status")["checks"], 0)
        self.assertEqual(json.loads(self.settings.read_bytes())["instance_name"], "Observatory")

    def test_escaped_name(self):
        self.request("/api/v1/settings", "PUT", {"instance_name": "<script>bad()</script>"})
        self.assertIn("&lt;script&gt;", self.request("/"))

    def test_damaged_config(self):
        self.settings.write_text("not valid JSON")
        self.request("/health/ready", code=503)
        self.request("/health/live")
        self.request("/api/v1/settings", "PUT", {"instance_name": "X"}, 503)
        self.assertEqual(self.settings.read_text(), "not valid JSON")

    def test_missing_data(self):
        self.db.rename(self.data / "moved.db")
        self.request("/health/ready", code=503)
        self.assertFalse(self.db.exists())

    def test_concurrent_checks(self):
        with ThreadPoolExecutor(4) as pool:
            tokens = list(pool.map(lambda _: self.request("/api/v1/checks", "POST",
                                                        code=201)["token"], range(12)))
        self.assertEqual(len(set(tokens)), 12)
        status = self.request("/api/v1/status")
        self.assertEqual(status["checks"], 12)
        self.assertEqual(len(status["recent"]), 5)

    def test_incompatible_schema(self):
        self.stop(self.proc)
        with sqlite3.connect(self.db) as db:
            db.execute("PRAGMA user_version=100")
        db.close()
        with self.assertRaisesRegex(RuntimeError, "Unsupported database version"):
            Store(self.config, self.data).start()

    def test_overlapping_mounts(self):
        with self.assertRaises(ValueError):
            Store(self.config, self.config / "nested").start()

    def test_sandbox_http(self):
        body = {"scope":"synthetic", "authorized":True, "veto":False,
                "event_id":"event", "candidate_id":"test", "case":1}
        for change in (dict(scope="private"), dict(text="secret"), dict(pin=True),
                       dict(case=False), dict(authorized="yes"), dict(case=19)):
            res = self.request("/api/v1/jobs", "POST", body | change, 422)
            self.assertNotIn("secret", str(res))
        self.request("/api/v1/jobs", "POST", body | dict(veto=True), 403)
        self.request("/api/v1/jobs", "POST", body, 403, header=False)
        job = self.request("/api/v1/jobs", "POST", body, 202)["id"]
        self.assertEqual(self.request("/api/v1/jobs", "POST", body, 202)["id"], job)
        self.request("/api/v1/jobs", "POST", body | dict(case=2), 409)
        for _ in range(100):
            if self.request("/api/v1/jobs/" + job)["state"] == "done":
                break
            time.sleep(.02)
        self.assertEqual(self.request("/api/v1/records/" + job)["decision"], "KEEP")
        self.assertEqual(self.request("/api/v1/records?limit=1")[0]["job_id"], job)
        self.assertEqual(self.request("/api/v1/records?offset=1"), [])
        self.request("/api/v1/records/missing", code=404)
        self.stop(self.proc)
        self.start()
        self.assertEqual(self.request("/api/v1/status")["sandbox"]["records"], 1)

    def test_stdin_submission(self):
        from observatory.fixtures import simulate
        env = dict(os.environ, OBSERVATORY_PASSWORD="testing-only-locally", OBSERVATORY_INGEST="testing-credential-not-for-deployment", LLAMA_ORIGIN="", OBSERVATORY_CONFIG=str(self.config), OBSERVATORY_DATA=str(self.data))
        def send(body, *args):
            return subprocess.run([sys.executable, "-m", "observatory.submit", *args],
                                  cwd=ROOT, input=json.dumps(body), capture_output=True,
                                  text=True, env=env, timeout=10)
        body = {"scope":"synthetic", "authorized":True, "veto":False,
                "event_id":"stdin", "candidate_id":"one",
                "sample":{"evidence":"A made-up question", "mock_response":simulate(8)}}
        bad = send(body | {"veto":True}, "--override", "pin")
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn("made-up", bad.stderr)
        run = send(body)
        self.assertEqual(run.returncode, 0, run.stderr)
        path = "/api/v1/jobs/" + json.loads(run.stdout)["id"]
        for _ in range(100):
            detail = self.request(path)
            if detail["state"] == "done":
                break
            time.sleep(.05)
        self.assertEqual(detail["record"]["evidence"], "A made-up question")
        self.assertEqual(detail["decision"], "SEED")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM pending_samples").fetchone()[0], 0)
        db.close()
