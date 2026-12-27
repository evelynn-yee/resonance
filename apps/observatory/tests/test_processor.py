import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from observatory.fixtures import simulate
from observatory.policy import Submission, route
from observatory.processor import Processor, Reject, Verified
from observatory.storage import Store

EXPECTED = ("KEEP KEEP KEEP KEEP SEED KEEP KEEP SEED PROTECT PROTECT PASS PASS "
            "PASS PASS REVIEW KEEP REVIEW PASS").split()


def candidate(case=1, **fields):
    return Submission.model_validate(dict(scope="synthetic", authorized=True, veto=False,
                                          event_id="e1", candidate_id=f"c{case}", case=case) | fields)


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.store = Store(root/"config", root/"data")
        self.store.start()
        self.p = Processor(self.store)

    def test_reference_set(self):
        ids = self.p.run_examples()
        for _ in range(18):
            self.assertTrue(self.p.process_one())
        self.assertFalse(self.p.process_one())
        jobs = [self.p.job(i) for i in ids]
        self.assertEqual([j["decision"] for j in jobs], EXPECTED)
        self.assertEqual(self.p.run_examples(), ids)
        self.assertEqual(self.p.overview()["records"], 11)
        self.assertEqual(self.p.overview()["reviews"], 4)
        for j in jobs:
            if j["decision"] == "PASS":
                self.assertNotIn("record", j)
                self.assertNotIn("review", j)
            elif j["decision"] == "REVIEW":
                self.assertNotIn("record", j)
            else:
                self.assertFalse(j["record"]["training_allowed"])
        self.assertTrue(jobs[15]["record"]["seed"])
        self.assertTrue(jobs[16]["review"]["protected"])
        self.assertTrue(jobs[8]["record"]["prior_evidence"])
        self.assertTrue(jobs[8]["record"]["protected"])

    def test_authorization_precedes_everything(self):
        self.p.scorer = Mock()
        for bad in (candidate(veto=True), candidate(authorized=False)):
            with self.assertRaises(Reject) as err:
                self.p.submit(bad, verified=Verified.PIN)
            self.assertEqual(err.exception.status, 403)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
        self.p.scorer.assert_not_called()

    def test_explicit_bypasses_scoring(self):
        for case, override, action in [(11, Verified.PIN, "PIN"), (12, Verified.REMEMBER, "KEEP"),
                                      (13, Verified.PROJECT, "KEEP")]:
            job = self.p.job(self.p.submit(candidate(case), verified=override))
            self.assertEqual(job["decision"], action)
            self.assertEqual(job["record"]["protected"], action == "PIN")
            self.assertFalse(job["attempts"])
        self.assertFalse(self.p.process_one())

    def test_correction_links_in_place(self):
        old = self.p.submit(candidate(), verified=Verified.REMEMBER)
        change = candidate(2, parent=old)
        new = self.p.submit(change, verified=Verified.CORRECT)
        self.assertEqual(self.p.job(old)["record"]["superseded_by"], new)
        self.assertEqual(self.p.job(new)["links"], [{"relation":"corrects", "target":old}])
        self.assertEqual(self.p.submit(change, verified=Verified.CORRECT), new)
        with self.assertRaises(Reject):
            self.p.submit(candidate(3, parent=old), verified=Verified.CORRECT)

    def test_replay_and_reflection(self):
        old = self.p.submit(candidate(), verified=Verified.REMEMBER)
        replay = self.p.job(self.p.submit(candidate(2, duplicate_of=old)))
        self.assertEqual(replay["links"][0]["target"], old)
        self.assertEqual(replay["decision"], "LINK")
        self.assertEqual(replay["attempts"], [])
        job = self.p.submit(candidate(7, origin="reflection", parent=old))
        self.p.process_one()
        self.assertEqual(self.p.job(job)["decision"], "REVIEW")
        self.assertEqual(self.p.overview()["records"], 1)

    def test_origin_not_a_weight(self):
        for origin in ("self", "user", "external", "shared", None):
            j = self.p.submit(candidate(3, origin=origin, event_id=str(origin)))
            self.p.process_one()
            self.assertEqual(self.p.job(j)["decision"], "KEEP")

    def test_pass_drops_work_and_reason(self):
        self.p.scorer = lambda _: simulate(11).replace("Preset", "private-marker")
        j = self.p.submit(candidate(11))
        self.p.process_one()
        self.assertEqual(self.p.job(j)["decision"], "PASS")
        with self.store.connection() as db:
            self.assertIsNone(db.execute("SELECT case_number FROM jobs").fetchone()[0])
            self.assertNotIn("private-marker", " ".join(db.iterdump()))

    def test_atomic_duplicate_and_backpressure(self):
        self.p.capacity = 1
        with ThreadPoolExecutor(6) as pool:
            ids = list(pool.map(lambda _: self.p.submit(candidate()), range(12)))
        self.assertEqual(len(set(ids)), 1)
        with self.assertRaises(Reject) as err:
            self.p.submit(candidate(2, candidate_id="c1"))
        self.assertEqual(err.exception.status, 409)
        with self.assertRaises(Reject) as err:
            self.p.submit(candidate(2))
        self.assertEqual(err.exception.status, 429)
        self.assertTrue(self.p.process_one())
        self.assertFalse(self.p.process_one())

    def test_crash_after_claim(self):
        job = self.p.submit(candidate())
        script = """
import os,sys
from pathlib import Path
from observatory.processor import Processor
from observatory.storage import Store
p=Processor(Store(Path(sys.argv[1]), Path(sys.argv[2])))
assert p.claim()
os._exit(23)
"""
        proc = subprocess.run([sys.executable, "-c", script, self.store.config, self.store.data])
        self.assertEqual(proc.returncode, 23)
        self.assertEqual(self.p.job(job)["state"], "running")
        fresh = Processor(self.store)
        fresh.recover()
        self.assertTrue(fresh.process_one())
        self.assertFalse(fresh.process_one())
        self.assertEqual([a["outcome"] for a in fresh.job(job)["attempts"]], ["interrupted","KEEP"])
        self.assertEqual(fresh.overview()["records"], 1)

    def test_inference_outside_transaction(self):
        def scorer(case):
            with self.store.connection() as db:
                db.execute("BEGIN IMMEDIATE")
            return simulate(case)
        self.p.scorer = scorer
        job = self.p.submit(candidate())
        self.p.process_one()
        self.assertEqual(self.p.job(job)["decision"], "KEEP")

    def test_timeout_and_bad_output(self):
        for idx, scorer in enumerate([Mock(side_effect=TimeoutError), lambda _: "oops"]):
            self.p.scorer = scorer
            j = self.p.submit(candidate(event_id=f"source{idx}"))
            self.p.process_one()
            self.assertEqual(self.p.job(j)["decision"], "REVIEW")
        self.assertEqual(self.p.overview()["records"], 0)

    def test_strict_output(self):
        valid = json.loads(simulate(1))
        for change in (dict(E=True), dict(E=2.0), dict(E=4), dict(E=-1), dict(why=" "),
                       dict(challenge="false"), dict(extra="PIN"), dict(F=1)):
            self.assertEqual(route(json.dumps(valid | change)).action, "REVIEW")
        self.assertEqual(route(simulate(9)).action, "REVIEW")
        self.assertEqual(route(simulate(1).replace("{", '{"E":2,')).action, "REVIEW")
        self.assertEqual(route("{}").action, "REVIEW")
        self.assertEqual(route("not json").action, "REVIEW")
