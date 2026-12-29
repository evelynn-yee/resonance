import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_foundation
from test_llama import Handler
from observatory import library, llama
from observatory.card_demo import retain
from observatory.processor import Processor, Reject
from observatory.storage import Store
from observatory.verify import verify


class ReadingModel(Handler):
    def do_POST(self):
        s = self.server
        s.body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        s.started.set()
        s.release.wait(4)
        self.reply(dict(model="demo", choices=[dict(finish_reason="stop",
                                                    message=dict(content=s.result))]))


class Cards(unittest.TestCase):
    start = test_foundation.Foundation.start
    stop = test_foundation.Foundation.stop
    request = test_foundation.Foundation.request
    base = "/api/v1/cards"

    def setUp(self):
        test_foundation.Foundation.setUp(self)
        self.store = Store(self.config, self.data)
        self.key = self.post("/demo", {})["id"]
        data = self.get()
        self.c = data["cards"][0]
        self.path = "/" + str(self.key)
        self.record = next(s for s in data["sources"] if s["origin"] == "self")
        self.item = dict(grant=self.record["grant_id"], revision=None)
        self.edit = dict(field="desires", value="Study maps", previous=0)

    def get(self):
        return self.request(self.base)

    def post(self, path, body, code=200):
        return self.request(self.base + path, "POST", body, code)

    def model(self):
        s = ThreadingHTTPServer(("127.0.0.1", 0), ReadingModel)
        s.started, s.release = threading.Event(), threading.Event()
        s.release.set()
        s.result = json.dumps(dict(field="desires", value="Explore maps", reason="Explicit",
                                   basis="stated"))
        threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        p = llama.Profile(model="demo", url="http://127.0.0.1:%s" % s.server_port)
        self.item["revision"] = llama.snapshot(self.store, p)
        with self.store.connection() as db:
            db.execute("UPDATE runtime SET active=?", (self.item["revision"],))
        return s

    def test_owner_only_and_no_spoofed_author(self):
        for path in ("/cards", self.base):
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(self.url + path, headers={"Authorization":
                        "Bearer testing-credential-not-for-deployment"}))
            err.exception.close()
            self.assertEqual(err.exception.code, 401)
        self.request(self.base + "/demo", "POST", {}, 403, header=False)
        self.post(self.path + "/edit", dict(self.edit, author="agent"), 422)
        self.post(self.path + "/edit", dict(self.edit, field="role"), 422)
        with self.store.connection() as db:
            with self.assertRaises(Reject):
                library.edit(db, self.key, library.Edit(**self.edit), agent="other")
            library.edit(db, self.key, library.Edit(**self.edit), agent=self.c["observer"])
        self.assertEqual(self.get()["cards"][0]["entries"]["desires"]["author"], "agent")

    def test_direction_and_one_soul(self):
        pair = dict(observer="owl", subject="rook", kind="person")
        key = self.post("", pair)
        self.assertEqual(key, self.post("", pair))
        self.post("", dict(pair, kind="soul"), 422)
        self.post("", dict(pair, observer="rook"), 422)
        other = self.post("", dict(pair, observer="rook", subject="owl"))
        self.assertNotEqual(key, other)
        self.assertEqual(len(self.get()["cards"]), 7)
        self.post("/%d/interpret" % key["id"], self.item, 409)

    def test_review_edit_clear_and_restart(self):
        rid = self.post(self.path + "/interpret", self.item)["id"]
        self.assertFalse(self.get()["cards"][0]["entries"])
        self.post(self.path + "/edit", dict(self.edit, proposal=rid))
        data = self.get()
        self.assertEqual(data["runs"][0]["state"], "revised")
        entry = data["cards"][0]["entries"]["desires"]
        self.assertEqual(entry["author"], "owner")
        self.post(self.path + "/edit", self.edit, 409)
        self.post(self.path + "/edit", dict(self.edit, previous=entry["id"], value=None))
        self.stop(self.proc)
        verify(self.store)
        self.start()
        c = self.get()["cards"][0]
        self.assertFalse(c["entries"])
        self.assertEqual(len(c["history"]), 2)

    def test_stale_proposal_and_dismiss(self):
        rid = self.post(self.path + "/interpret", self.item)["id"]
        self.post(self.path + "/edit", self.edit)
        self.post(self.path + "/edit", dict(self.edit, proposal=rid,
                  previous=self.get()["cards"][0]["versions"]["desires"]), 409)
        self.post(self.path + "/dismiss/" + str(rid), {})
        self.assertEqual(self.get()["runs"][0]["state"], "dismissed")

    def test_withdraw_rebind_and_correction_do_not_resurrect(self):
        for attempt in range(2):
            rid = self.post(self.path + "/interpret", self.item)["id"]
            self.post(self.path + "/edit", dict(self.edit, proposal=rid,
                      previous=self.get()["cards"][0]["versions"].get("desires", 0)))
            old_version = self.get()["cards"][0]["versions"]["desires"]
            if not attempt:
                self.post(self.path + "/withdraw/" + self.item["grant"], {})
                self.post(self.path + "/bind/" + self.record["id"], {})
                self.post(self.path + "/interpret", self.item, 409)
                self.item["grant"] = next(s["grant_id"] for s in self.get()["sources"]
                                          if s["id"] == self.record["id"])
            else:
                retain(Processor(self.store), "revised", "Correction.", parent=self.record["id"])
            data = self.get()
            self.assertEqual(data["runs"][0]["state"], "unavailable")
            self.assertFalse(data["cards"][0]["history"])
            self.post(self.path + "/edit", dict(self.edit, previous=old_version), 409)
            self.assertNotIn("Study maps", json.dumps(data))

    def test_model_minimal_context_and_no_automatic_edits(self):
        s = self.model()
        self.post(self.path + "/edit", self.edit)
        self.post(self.path + "/interpret", dict(self.item, revision="old"), 409)
        self.assertFalse(s.started.is_set())
        self.assertEqual(self.post(self.path + "/interpret", self.item)["state"], "pending")
        self.assertEqual(json.loads(s.body["messages"][1]["content"]),
                         {"observation": self.record["evidence"]})
        self.assertNotIn("Study maps", json.dumps(s.body))
        self.assertEqual(s.body["response_format"]["type"], "json_schema")
        self.assertEqual(self.get()["cards"][0]["entries"]["desires"]["value"], "Study maps")
        for raw in ("not-json", s.result.replace("desires", "role"),
                    s.result.replace("{", '{"author":"agent",')):
            s.result = raw
            self.assertEqual(self.post(self.path + "/interpret", self.item)["state"], "failed")
        with self.store.connection() as db:
            db.execute("UPDATE runtime SET paused='operator'")
        self.post(self.path + "/interpret", self.item, 409)

    def test_withdraw_during_model_request(self):
        s = self.model()
        s.release.clear()
        with ThreadPoolExecutor() as pool:
            job = pool.submit(self.post, self.path + "/interpret", self.item)
            try:
                self.assertTrue(s.started.wait(3))
                self.assertEqual(self.get()["runs"][0]["state"], "running")
                self.post(self.path + "/withdraw/" + self.item["grant"], {})
            finally:
                s.release.set()
            self.assertEqual(job.result()["state"], "failed")
        self.assertNotIn("Explore maps", json.dumps(self.get()))

    def test_pipeline_owner_controls(self):
        plan = self.get()["pipeline"]
        roles = dict(router=dict(provider="openai", model="one"), interpreter=dict(provider="llama", model="two"))
        body = dict(roles=roles, revision=plan["revision"])
        self.request(self.base + "/models", "POST", body, 403, header=False)
        self.post("/models", dict(body, url="https://example.invalid"), 422)
        self.post("/models", body)
        self.post("/models", body, 409)
        self.assertEqual(self.get()["pipeline"]["roles"], roles)
        self.post(self.path + "/route", dict(self.item, revision=plan["revision"]), 409)
        self.assertEqual(self.post(self.path + "/route", self.item)["state"], "pending")
        self.assertEqual(self.get()["runs"][0]["route"], "escalate")
