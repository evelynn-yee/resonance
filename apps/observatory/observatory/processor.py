"""Single-process durable queue. SQLite transactions never span scorer calls."""
from contextlib import nullcontext
import hashlib
import json
import logging
import threading
from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from .fixtures import EXAMPLES, REVISION, simulate
from .policy import Candidate, Decision, Sample, Submission, route
from .storage import Store
from . import llama

log = logging.getLogger("uvicorn.error")


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Reject(Exception):
    def __init__(self, status, reason):
        self.status = status
        self.reason = reason
        super().__init__(reason)


class Verified(Enum):
    """Internal only. Future authenticated controller supplies these, not candidate data."""
    PIN = "pin"
    REMEMBER = "remember"
    PROJECT = "confirmed-project-decision"
    CORRECT = "correction"


class Processor:
    def __init__(self, store: Store, scorer=simulate, capacity=128):
        self.store, self.scorer, self.capacity = store, scorer, capacity
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.thread = threading.Thread(target=self._run, name="observatory", daemon=True)

    def start(self):
        self.recover()
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        self.thread.join(timeout=5)

    def recover(self):
        # Only one worker process may own this database.
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE attempts SET finished=?, outcome='interrupted' WHERE finished IS NULL",
                       (now(),))
            db.execute("UPDATE jobs SET state='queued' WHERE state='running'")

    def submit(self, item: Candidate, *, verified: Verified | None = None,
               sample: Sample | llama.Evidence | None = None, _reference=False, revision=None, retry_of=None,
               transaction=None, scored=False, provenance=None):
        # Commit an already scored observation and its card update atomically.
        if scored and (not isinstance(sample, Sample) or verified or item.duplicate_of):
            raise Reject(422, "Expected one scored observation")
        live = isinstance(sample, llama.Evidence)
        if live != bool(revision) or (live and (verified or item.duplicate_of)):
            raise Reject(422, "Wrong scorer for submission")
        if item.veto or not item.authorized or item.scope not in ("synthetic", "personal"):
            raise Reject(403, "Not authorized for storage")
        if item.case is not None and item.scope != "synthetic":
            raise Reject(422, "Preset examples are synthetic")
        if (item.case is None) != (sample is not None):
            raise Reject(422, "Expected one sample or fixture")
        if not _reference and item.event_id == REVISION:
            raise Reject(409, "Reserved diagnostic event")
        if verified is not None and not isinstance(verified, Verified):
            raise Reject(403, "Unverified instruction")
        if verified is Verified.CORRECT and not item.parent:
            raise Reject(422, "Correction requires a prior record")
        if item.duplicate_of and (item.parent or verified):
            raise Reject(422, "Do not combine a replay with another operation")
        if item.origin == "reflection" and not (item.parent or item.duplicate_of):
            raise Reject(422, "Reflection requires a parent")

        key = (item.scope, item.event_id, item.candidate_id)
        payload = sample.model_dump_json() if sample else ""
        fingerprint = hashlib.sha256((item.model_dump_json() + str(verified) + payload).encode()).hexdigest()
        if provenance:
            fingerprint = hashlib.sha256((fingerprint + json.dumps(provenance)).encode()).hexdigest()
        with (self.store.connection() if transaction is None else nullcontext(transaction)) as db:
            if transaction is None:
                db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id,fingerprint FROM jobs WHERE scope=? AND event_id=? "
                             "AND candidate_id=?", key).fetchone()
            if old:
                if old["fingerprint"] != fingerprint:
                    raise Reject(409, "Conflicting reuse of candidate key")
                return old["id"]
            if retry_of:
                if not live or not db.execute(
                    "SELECT 1 FROM reviews r JOIN jobs j ON j.id=r.job_id "
                    "WHERE r.job_id=? AND j.scope=?", (retry_of, item.scope)
                ).fetchone():
                    raise Reject(409, "No review to retry")
            target = item.parent or item.duplicate_of
            if target:
                prior = db.execute("SELECT j.id,r.superseded_by FROM jobs j JOIN records r ON "
                                   "j.id=r.job_id WHERE j.id=? AND j.scope=?", (target, item.scope)).fetchone()
                if not prior:
                    raise Reject(409, "Referenced record not available in this scope")
                if verified is Verified.CORRECT and prior["superseded_by"]:
                    raise Reject(409, "Prior claim is already superseded")
            if live:
                state = db.execute('SELECT active,paused FROM runtime').fetchone()
                if state['active'] != revision or state['paused']:
                    raise Reject(409, "Profile changed or scoring paused")
                llama.load(self.store, revision)
            if not verified and not item.duplicate_of:
                count = db.execute("SELECT count(*) FROM jobs WHERE state IN ('running','queued')").fetchone()[0]
                if count >= self.capacity:
                    raise Reject(429, "Queue full; retry later")
            job = uuid4().hex
            db.execute("INSERT INTO jobs(id,scope,event_id,candidate_id,fingerprint,revision,created,"
                       "state,case_number,origin) VALUES(?,?,?,?,?,?,?,'queued',?,?)",
                       (job, *key, fingerprint, revision or REVISION, now(), item.case, item.origin))
            if sample and not item.duplicate_of:
                db.execute("INSERT INTO pending_samples VALUES(?,?)", (job, payload))
            if retry_of:
                db.execute("INSERT INTO links VALUES(?,?,?)", (job, retry_of, "retry"))
            if target:
                relation = ("retelling" if item.duplicate_of else
                            "corrects" if verified is Verified.CORRECT else "parent")
                db.execute("INSERT INTO links VALUES(?,?,?)", (job, target, relation))
            if item.duplicate_of:
                db.execute("UPDATE jobs SET state='done',decision='LINK',rule='retelling',"
                           "case_number=NULL,finished=? WHERE id=?", (now(), job))
            elif scored:
                decision = route(sample.mock_response, verified_f=0, prior=sample.prior is not None)
                self._finish(db, job, sample, decision)
            elif verified:
                action = "PIN" if verified is Verified.PIN else "KEEP"
                if verified is Verified.CORRECT:
                    db.execute("UPDATE records SET superseded_by=? WHERE job_id=?", (job, target))
                self._finish(db, job, sample or EXAMPLES[item.case - 1],
                             Decision(action, verified.value, protected=action == "PIN"))
        self.wake.set()
        return job

    def claim(self):
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT j.*,s.payload FROM jobs j LEFT JOIN pending_samples s ON j.id=s.job_id WHERE j.state='queued' AND (j.revision=? OR (SELECT paused FROM runtime) IS NULL) ORDER BY j.created,j.rowid LIMIT 1", (REVISION,)).fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET state='running' WHERE id=?", (row["id"],))
            attempt = db.execute("INSERT INTO attempts(job_id,started) VALUES(?,?)",
                                 (row["id"], now())).lastrowid
            return dict(row), attempt

    def process_one(self):
        claimed = self.claim()
        if claimed is None:
            return False
        job, attempt = claimed
        case = job["case_number"]
        # No re-interpretation of work queued under another fixture revision.
        live = job["revision"] != REVISION
        example = profile = latency = pause = None
        if live:
            try:
                example = llama.Evidence.model_validate_json(job['payload'])
                profile = llama.load(self.store,job['revision'])
                import os
                allowed = os.getenv('LLAMA_ORIGIN','').strip().rstrip('/')
                if allowed and allowed!=profile.url:
                    raise ValueError('Endpoint no longer allowed')
                if job['origin'] == 'reflection':
                    example = example.model_copy(update={'verified_f':0})
                with llama.LOCK:
                    reply = llama.score(profile,example)
                result, latency = reply.decision, reply.ms
                if result.action == "REVIEW" and not result.score:
                    pause = result.rule
            except Exception:
                pause = 'revision-unavailable'
                result = Decision("REVIEW", pause)
        else:
            sample = Sample.model_validate_json(job["payload"]) if job["payload"] else None
            example = sample or EXAMPLES[case - 1]
            try:
                raw = sample.mock_response if sample else self.scorer(case)
                recurrence = sample.verified_f if sample else example.recurrence
                result = route(raw, verified_f=0 if job["origin"] == "reflection" else recurrence,
                               prior=example.prior is not None)
            except TimeoutError:
                result = Decision("REVIEW", "timeout")
            except Exception:
                result = Decision("REVIEW", "scorer-error")
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("UPDATE attempts SET finished=?,outcome=? WHERE id=? AND finished IS NULL",
                                 (now(), result.action, attempt)).rowcount
            if changed:
                if pause:
                    db.execute("UPDATE runtime SET paused=?", (pause,))
                if profile:
                    db.execute("UPDATE attempts SET model=?,mode=?,latency_ms=? WHERE id=?",
                               (profile.model,profile.mode,latency,attempt))
                self._finish(db, job["id"], example, result)
        return True

    @staticmethod
    def _finish(db, job, example, result):
        db.execute("DELETE FROM pending_samples WHERE job_id=?", (job,))
        score = result.score.model_dump_json() if result.score else None
        values = (job, example.evidence if example else "Unavailable fixture revision",
                  score, result.protected, example.prior if example else None)
        if result.action == "REVIEW":
            db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?)", (*values,getattr(example,"verified_f",0)))
        elif result.action != "PASS":
            db.execute("INSERT INTO records(job_id,evidence,score,protected,prior_evidence,seed) "
                       "VALUES(?,?,?,?,?,?)", (*values, result.action == "SEED" or
                                               bool(result.score and result.score.seed)))
        db.execute("UPDATE jobs SET state='done',finished=?,decision=?,rule=?,case_number=NULL,"
                   "origin=CASE WHEN ?='PASS' THEN NULL ELSE origin END WHERE id=?",
                   (now(), result.action, result.rule, result.action, job))
        if result.action == "PASS":
            db.execute("DELETE FROM links WHERE job_id=? AND relation!='retry'", (job,))

    def _run(self):
        while not self.stop.is_set():
            self.wake.clear()
            try:
                while not self.stop.is_set() and self.process_one():
                    pass
                self.wake.wait(timeout=2)  # The host-only CLI can enqueue externally.
            except Exception as exc:
                log.error("Queue paused (%s); retrying.", type(exc).__name__)
                if self.stop.wait(2):
                    return
                while not self.stop.is_set():
                    try:
                        self.recover()
                        break
                    except Exception:
                        self.stop.wait(2)

    def job(self, job_id):
        with self.store.connection() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT id,state,scope,event_id,candidate_id,created,finished,revision,"
                             "origin,decision,rule FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise Reject(404, "Unknown job")
            result = dict(row)
            result["attempts"] = [dict(a) for a in db.execute(
                "SELECT started,finished,outcome,model,mode,latency_ms FROM attempts WHERE job_id=? ORDER BY id", (job_id,))]
            result["links"] = [dict(a) for a in db.execute(
                "SELECT target,relation FROM links WHERE job_id=?", (job_id,))]
            for table in ("records", "reviews"):
                detail = db.execute(f"SELECT * FROM {table} WHERE job_id=?", (job_id,)).fetchone()
                if detail:
                    result["record" if table == "records" else "review"] = dict(detail) | {
                        "score": json.loads(detail["score"]) if detail["score"] else None,
                        "protected": bool(detail["protected"]), "training_allowed": False}
            resolution = db.execute("SELECT * FROM resolutions WHERE job_id=?", (job_id,)).fetchone()
            if resolution:
                result["resolution"] = dict(resolution)
            result['related'] = [dict(x) for x in db.execute(
                'SELECT job_id,relation FROM links WHERE target=?',(job_id,))]
            return result

    def overview(self):
        with self.store.connection() as db:
            db.execute("BEGIN")
            counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
            return {"queued": counts.get("queued", 0), "running": counts.get("running", 0),
                    "done": counts.get("done", 0), "revision": REVISION,
                    "records": db.execute("SELECT count(*) FROM records").fetchone()[0],
                    "reviews": db.execute("SELECT count(*) FROM jobs LEFT JOIN resolutions ON jobs.id=resolutions.job_id WHERE decision IN ('REVIEW','PROTECT') AND resolutions.job_id IS NULL").fetchone()[0]}

    def records(self, limit, offset):
        with self.store.connection() as db:
            rows = db.execute("SELECT r.job_id,r.evidence,r.seed,r.protected,r.superseded_by,"
                              "j.created,j.origin,j.decision FROM records r JOIN jobs j ON j.id=r.job_id "
                              "ORDER BY seq DESC LIMIT ? OFFSET ?", (limit, offset))
            return [dict(row) for row in rows]

    def run_examples(self):
        # Stable keys: a refresh or interrupted request can safely submit the same set.
        return [self.submit(Submission(scope="synthetic", authorized=True, veto=False,
                                       event_id=REVISION, candidate_id=f"sample-{n}", case=n), _reference=True)
                for n in range(1, len(EXAMPLES) + 1)]
