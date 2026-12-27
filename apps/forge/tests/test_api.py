import io
import json
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from forge.controller import create
from forge.protocol import VERSION, fixture, inspect_bundle


class Api(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create(self.tmp.name, "p" * 20)
        self.a = TestClient(self.app, headers={"x-forge": "1"})
        self.a.auth = ("owner", "p" * 20)
        self.w = TestClient(self.app)
        self.d = self.a.post("/api/sample").json()["id"]
        self.q = {"name": "Pilot", "data": self.d, "accumulation": 1, "every": 1}
        self.poll = {
            "ready": True,
            "version": VERSION,
            "models": ["tiny"],
            "hardware": {},
        }

    def pair(self):
        req = dict(name="test", **self.a.post("/api/pair").json())
        key = self.w.post("/worker/pair", json=req).json()["key"]
        self.assertEqual(self.w.post("/worker/pair", json=req).status_code, 403)
        self.w.headers["Authorization"] = "Bearer " + key

    def claim(self):
        self.pair()
        self.id = self.a.post("/api/jobs", json=self.q).json()["id"]
        j = self.w.post("/worker/poll", json=self.poll).json()
        self.w.headers["X-Lease"] = j["lease"]
        self.path = "/worker/" + self.id + "/"
        self.ctrl = "/api/jobs/" + self.id + "/"

    def state(self):
        return self.a.get("/api/state").json()

    def test_auth(self):
        self.assertEqual(self.w.get("/api/state").status_code, 401)
        self.assertEqual(self.w.post("/worker/poll", json=self.poll).status_code, 401)
        self.a.headers.pop("x-forge")
        self.assertEqual(self.a.post("/api/pair").status_code, 403)

    def test_bad_job(self):
        for arg in [
            {"cmd": "anything"},
            {"rank": 0},
            {"model": "custom"},
            {"method": "qlora"},
            {"model": "Qwen/Qwen3-8B", "revision": "main"},
        ]:
            self.assertEqual(
                self.a.post("/api/jobs", json={**self.q, **arg}).status_code, 422
            )

    def test_import(self):
        self.assertEqual(self.a.post("/api/import", content=fixture()).status_code, 409)
        self.assertEqual(self.a.post("/api/import", content=b"wrong").status_code, 400)
        for mode in ("checksum", "authorization", "leak", "extra"):
            z = zipfile.ZipFile(io.BytesIO(fixture()))
            files = {k: z.read(k) for k in z.namelist()}
            m = json.loads(files["lineage.local.json"])
            if mode == "checksum":
                files["train.jsonl"] += b" "
            if mode == "authorization":
                m["synthetic"] = False
            if mode == "leak":
                m["rows"][0]["refs"] = m["rows"][-1]["refs"]
            if mode == "extra":
                files["../x"] = b"x"
            files["lineage.local.json"] = json.dumps(m).encode()
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as o:
                for k, v in files.items():
                    o.writestr(k, v)
            self.assertEqual(
                self.a.post("/api/import", content=b.getvalue()).status_code, 400
            )

    def test_lease(self):
        self.claim()
        self.assertEqual(self.w.post("/worker/poll", json=self.poll).json(), {})
        self.assertEqual(
            self.w.get(self.path + "file/lineage.local.json").status_code, 404
        )
        self.assertEqual(
            self.w.get(self.path + "file/train.jsonl").content,
            inspect_bundle(fixture())[1]["train.jsonl"],
        )
        self.assertNotIn("lease", self.state()["jobs"][0])
        with patch("forge.controller.now", return_value=4000000000):
            self.assertEqual(self.state()["jobs"][0]["status"], "interrupted")
            self.assertEqual(
                self.w.get(self.path + "file/train.jsonl").status_code, 409
            )
            self.assertTrue(self.a.post(self.ctrl + "resume").is_success)
            self.assertTrue(
                self.w.post("/worker/poll", json=self.poll).json()["resume"]
            )
            self.assertEqual(
                self.w.get(self.path + "file/train.jsonl").status_code, 409
            )

    def test_control(self):
        self.claim()
        for a in ("pause", "resume", "hibernate"):
            self.assertTrue(self.a.post(self.ctrl + a).is_success)
            self.assertEqual(
                self.w.post(self.path + "tick", json={"status": "running"}).json()[
                    "command"
                ],
                "run" if a == "resume" else a,
            )
        self.w.post(self.path + "tick", json={"status": "sleeping"})
        self.assertTrue(self.a.post(self.ctrl + "resume").is_success)
        self.assertTrue(self.a.post(self.ctrl + "cancel").is_success)
        self.assertEqual(self.w.post("/worker/poll", json=self.poll).json(), {})

    def test_withdraw(self):
        self.claim()
        self.a.post("/api/withdraw/" + self.d)
        self.assertEqual(self.a.post("/api/jobs", json=self.q).status_code, 409)
        self.assertEqual(self.w.get(self.path + "file/train.jsonl").status_code, 409)
        self.assertEqual(self.state()["jobs"][0]["status"], "withdrawn")

    def test_revoke(self):
        self.claim()
        self.a.post("/api/revoke/" + self.state()["workers"][0]["id"])
        self.assertEqual(self.w.get(self.path + "file/train.jsonl").status_code, 401)

    def test_resume_upload(self):
        self.claim()
        m = {"digest": "0" * 64, "size": 4}
        self.w.post(self.path + "begin", json=m)
        self.w.post(self.path + "chunk?offset=0", content=b"ab")
        self.assertEqual(self.w.post(self.path + "begin", json=m).json()["offset"], 2)
        self.assertEqual(
            self.w.post(self.path + "chunk?offset=0", content=b"ab").status_code, 409
        )
        self.w.post(self.path + "chunk?offset=2", content=b"cd")
        self.assertEqual(self.w.post(self.path + "finish").status_code, 409)
        self.assertEqual(self.w.post(self.path + "begin", json=m).json()["offset"], 0)

    def test_cold_restart(self):
        self.claim()
        self.app = create(self.tmp.name, "p" * 20)
        self.a = TestClient(self.app)
        self.a.auth = ("owner", "p" * 20)
        self.assertEqual(self.state()["jobs"][0]["id"], self.id)
        self.assertEqual(self.state()["datasets"][0]["id"], self.d)

    def test_staging(self):
        self.pair()
        model = "Qwen/Qwen3-4B-Instruct-2507"
        rev = "1" * 40
        self.assertTrue(
            self.a.post(
                "/api/jobs", json=dict(self.q, model=model, revision=rev)
            ).is_success
        )
        poll = dict(self.poll, models=[model], staged=[model + "@" + "2" * 40])
        self.assertFalse(self.w.post("/worker/poll", json=poll).json())
        poll["staged"] = [model + "@" + rev]
        self.assertIn("lease", self.w.post("/worker/poll", json=poll).json())
