import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge.worker import allowed, cycle, origin, read, write
from tests import test_api


class Worker(unittest.TestCase):
    def test_origin(self):
        for bad in (
            "http://remote",
            "file:///a",
            "https://host/path",
            "https://me:key@host",
        ):
            with self.assertRaises(ValueError):
                origin(bad)
        self.assertEqual(origin("http://127.0.0.1:8767/"), "http://127.0.0.1:8767")

    def test_schedule(self):
        c = {"mode": "scheduled", "start": 22, "end": 6}
        self.assertTrue(allowed(c, 23))
        self.assertFalse(allowed(c, 6))
        with patch("forge.worker.idle", return_value=-1):
            self.assertFalse(allowed({"mode": "idle", "minutes": 1}))

    def test_pipeline(self):
        a = test_api.Api()
        a.setUp()
        self.addCleanup(a.doCleanups)
        a.pair()
        with tempfile.TemporaryDirectory() as folder:
            h = Path(folder)
            write(
                h / "config.json",
                {
                    "mode": "manual",
                    "gpu": False,
                    "docker": True,
                    "qlora": False,
                    "limit": 80,
                },
            )
            i = a.a.post("/api/jobs", json=a.q).json()["id"]
            self.assertTrue(cycle(a.w, h, 0.1))
            self.assertEqual(read(h / "config.json")["mode"], "disabled")
            self.assertFalse((h / "jobs" / i / "train.jsonl").exists())
            self.assertEqual(a.state()["jobs"][0]["status"], "done")
            self.assertEqual(a.a.get("/api/export/" + i).status_code, 409)
            self.assertNotIn("order", a.a.get("/api/review/" + i).json()[0])
            for idx in [0, 1]:
                a.a.post("/api/vote/" + i, json={"index": idx, "choice": 1})
            self.assertIn("order", a.a.get("/api/review/" + i).json()[0])
            self.assertTrue(a.a.get("/api/export/" + i).is_success)
            self.assertEqual(a.a.post("/api/select/" + i).json()["job"], i)
            self.assertIsNone(a.a.post("/api/select/" + i).json()["job"])
            a.a.post("/api/select/" + i)
            a.a.post("/api/withdraw/" + a.d)
            self.assertIsNone(a.state()["registry"][0]["job"])
            self.assertEqual(a.a.get("/api/export/" + i).status_code, 409)

    def test_live_hibernate(self):
        import threading
        import time

        a = test_api.Api()
        a.setUp()
        self.addCleanup(a.doCleanups)
        a.pair()
        with tempfile.TemporaryDirectory() as folder:
            h = Path(folder)
            write(
                h / "config.json",
                {
                    "mode": "available",
                    "gpu": False,
                    "docker": True,
                    "qlora": False,
                    "limit": 80,
                },
            )
            i = a.a.post("/api/jobs", json=a.q).json()["id"]

            def ctl(action):
                self.assertTrue(a.a.post("/api/jobs/" + i + "/" + action).is_success)

            errors = []

            def job():
                try:
                    cycle(a.w, h, 0.08)
                except Exception as e:  # noqa: BLE001 - relay any thread failure to test
                    errors.append(e)

            t = threading.Thread(target=job)
            t.start()

            def wait(st):
                for _ in range(160):
                    if a.state()["jobs"][0]["status"] == st:
                        return
                    if errors:
                        raise errors[0]
                    time.sleep(0.08)
                self.fail("State not reached: " + st)

            wait("running")
            ctl("pause")
            wait("paused")
            ctl("hibernate")
            t.join(20)
            self.assertFalse(t.is_alive())
            self.assertFalse(errors)
            wait("sleeping")
            ctl("resume")
            self.assertTrue(cycle(a.w, h, 0.08))
            wait("done")
            self.assertEqual(a.state()["jobs"][0]["metrics"]["step"], 4)
