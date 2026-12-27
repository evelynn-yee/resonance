"""Single-process controller. All state transitions are SQLite transactions."""

import base64
import hashlib
import json
import math
import os
import secrets
import sqlite3
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .protocol import (
    CHUNK,
    FILES,
    MAX_ZIP,
    MODELS,
    VERSION,
    Job,
    Pair,
    Poll,
    Recovery,
    Tick,
    Upload,
    Vote,
    encode,
    ensure,
    fixture,
    inspect_bundle,
    recovering,
    rows,
    sha,
)

LEASE = 120
ACTIVE = {"running", "paused", "uploading"}


def now():
    return int(time.time())


def token():
    return secrets.token_hex(24)


def need(cond, msg="Conflict", code=409):
    if not cond:
        raise HTTPException(code, msg)


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.transaction() as s:
            s.db.execute(
                "CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,payload TEXT,PRIMARY KEY(kind,id))"
            )
            s.db.execute(
                "CREATE TABLE IF NOT EXISTS points(job TEXT,time INTEGER,payload TEXT)"
            )
            s.db.execute("CREATE INDEX IF NOT EXISTS byjob ON points(job)")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.root / "forge.db", timeout=20)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield Session(db)
        finally:
            db.close()


class Session:
    def __init__(self, db):
        self.db = db

    def get(self, k, i, required=True):
        r = self.db.execute(
            "SELECT payload FROM records WHERE kind=? AND id=?", (k, i)
        ).fetchone()
        if r:
            return json.loads(r[0])
        need(not required, "Not found", 404)

    def all(self, k):
        return [
            json.loads(r[0])
            for r in self.db.execute(
                "SELECT payload FROM records WHERE kind=? ORDER BY rowid", (k,)
            )
        ]

    def put(self, k, d):
        self.db.execute(
            "INSERT INTO records VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET payload=excluded.payload",
            (k, d["id"], encode(d).decode()),
        )
        return d

    def auth(self, r):
        key = r.headers.get("authorization", "")
        w = self.get("workers", sha(key[7:].encode()), False)
        need(
            key.startswith("Bearer ") and w and not w["revoked"],
            "Pairing required",
            401,
        )
        return w

    def assigned(self, r, i):
        w = self.auth(r)
        j = self.get("jobs", i)
        need(
            j["status"] in ACTIVE
            and j["worker"] == w["id"]
            and j["until"] > now()
            and j["lease"] == r.headers.get("x-lease"),
            "Lost lease",
        )
        if not recovering(j["spec"]):
            need(self.get("datasets", j["spec"]["data"])["valid"], "Withdrawn")
        j["until"] = now() + LEASE
        w["seen"] = now()
        self.put("workers", w)
        self.put("jobs", j)
        return j


def public(j):
    d = {k: v for k, v in j.items() if k not in ("lease", "answers", "upload")}
    if j["status"] in ACTIVE and j["until"] <= now():
        d["status"] = "interrupted"
    d["votes"] = len(j.get("answers", []))
    return d


def safe_numbers(m):
    need(
        len(m) <= 32
        and all(
            len(k) <= 40
            and type(v) in (int, float)
            and abs(v) < 1e15
            and math.isfinite(v)
            for k, v in m.items()
        ),
        "Bad metrics",
        400,
    )


def check_recovery(path, spec):
    q = Recovery.model_validate(spec)
    with zipfile.ZipFile(path) as z:
        ensure(
            sorted(z.namelist()) == ["adapter.gguf", "job.json", "report.json"]
            and all(
                i.compress_type == 0
                and not i.flag_bits & 1
                and 0
                < i.file_size
                <= (1024**3 if i.filename == "adapter.gguf" else 1024**2)
                for i in z.infolist()
            ),
            "Unexpected recovery archive",
        )
        ensure(json.loads(z.read("job.json")) == spec, "Wrong job")
        r = json.loads(z.read("report.json"))
        ensure(
            r["target"] == q.target()
            and r["rank"] == q.rank
            and sha(encode(r["hashes"])) == q.fingerprint,
            "Wrong recovery pair",
        )
        with z.open("adapter.gguf") as f:
            ensure(f.read(4) == b"GGUF", "Not GGUF")
        with z.open("adapter.gguf") as f:
            ensure(
                hashlib.file_digest(f, "sha256").hexdigest() == r["adapter_sha256"],
                "Invalid adapter checksum",
            )
        details = r["matrices"]
        ensure(
            len(details) == len({d["name"] for d in details}) == q.matrices
            and all(0 <= d["after"] < d["before"] < 1e12 for d in details),
            "Invalid residuals",
        )
        before = math.hypot(*(d["before"] for d in details))
        after = math.hypot(*(d["after"] for d in details))
        ensure(before > 0, "Invalid baseline")
        gain = 100 * (1 - after / before)
        ensure(
            0 < gain <= 100 and math.isclose(gain, r["residual_reduction_pct"]),
            "Invalid reduction",
        )
        return gain


def review_archive(path, j, prompts):
    with zipfile.ZipFile(path) as z:
        names = {
            "adapter_config.json",
            "adapter_model.safetensors",
            "report.json",
            "job.json",
            "answers.json",
        }
        if j["spec"]["gguf"]:
            names.add("adapter.gguf")
        ensure(
            sorted(z.namelist()) == sorted(names)
            and all(
                i.compress_type == 0 and 0 < i.file_size <= 1024**3
                for i in z.infolist()
            ),
            "Unexpected artifact",
        )
        for name in names:
            if name.endswith(".json"):
                ensure(z.getinfo(name).file_size < 1024**2, "Report too large")
        ensure(
            all(not z.getinfo(name).flag_bits & 1 for name in names)
            and z.testzip() is None
            and json.loads(z.read("job.json")) == j["spec"],
            "Wrong job",
        )
        ensure(
            json.loads(z.read("adapter_config.json"))["peft_type"] == "LORA", "Not LoRA"
        )
        report = json.loads(z.read("report.json"))
        ensure(
            report["steps"] > 0 and math.isfinite(report["eval_loss"]), "Invalid report"
        )
        arr = json.loads(z.read("answers.json"))
        out = []
        ensure(len(arr) == min(len(prompts), j["spec"]["trials"]), "Missing responses")
        for group, m in zip(arr, prompts):
            ensure(
                len(group) == 4
                and all(isinstance(x, str) and len(x) <= 10000 for x in group),
                "Bad comparison",
            )
            order = list(range(4))
            secrets.SystemRandom().shuffle(order)
            out.append(
                {
                    "prompt": m[0]["content"],
                    "responses": [group[i] for i in order],
                    "order": order,
                }
            )
        return out


def create(root, password):
    ensure(
        password.isascii() and len(password) >= 16 and password.isprintable(),
        "Set OWNER_PASSWORD (16+ printable ASCII characters)",
    )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(root)
    app.state.store = store
    tx = store.transaction
    root = store.root
    auth = "Basic " + base64.b64encode(("owner:" + password).encode()).decode()

    @app.middleware("http")
    async def guard(r: Request, call_next):
        path = r.url.path
        if path != "/health" and not path.startswith("/worker/"):
            if not secrets.compare_digest(
                auth.encode(), r.headers.get("authorization", "").encode()
            ):
                return Response(
                    status_code=401, headers={"WWW-Authenticate": 'Basic realm="Forge"'}
                )
            if r.method != "GET" and r.headers.get("x-forge") != "1":
                return Response(status_code=403)
        if r.method == "POST":
            limit = (
                MAX_ZIP
                if path == "/api/import"
                else CHUNK
                if path.endswith("/chunk")
                else 32768
            )
            if (
                not r.headers.get("content-length", "").isdigit()
                or int(r.headers["content-length"]) > limit
                or "transfer-encoding" in r.headers
            ):
                return Response(status_code=413)
        res = await call_next(r)
        res.headers["Cache-Control"] = "no-store"
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return res

    @app.get("/health")
    def health():
        with tx() as s:
            s.db.execute("SELECT count(*) FROM records").fetchone()
        return {"version": VERSION}

    @app.get("/")
    def index():
        return FileResponse(Path(__file__).parent / "static/index.html")

    app.mount(
        "/static",
        StaticFiles(directory=Path(__file__).parent / "static"),
        name="static",
    )

    @app.get("/api/events")
    async def events(r: Request):
        import asyncio

        from fastapi.responses import StreamingResponse

        async def notifications():
            stamp = None
            while not await r.is_disconnected():
                current = (root / "forge.db").stat().st_mtime_ns
                if stamp != current:
                    stamp = current
                    yield "data: changed\n\n"
                else:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(3)

        return StreamingResponse(
            notifications(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.get("/api/state")
    def state():
        with tx() as s:
            return {
                "now": now(),
                "models": MODELS,
                "datasets": s.all("datasets"),
                "workers": s.all("workers"),
                "jobs": [public(j) for j in s.all("jobs")][::-1],
                "registry": s.all("registry"),
                "history": s.all("history"),
            }

    @app.post("/api/import")
    @app.post("/api/sample")
    async def add(r: Request):
        raw = fixture() if r.url.path.endswith("sample") else await r.body()
        try:
            d, items = inspect_bundle(raw)
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            IndexError,
            OSError,
            zipfile.BadZipFile,
            RuntimeError,
            OverflowError,
        ) as e:
            raise HTTPException(
                400,
                str(e)[:140] if type(e) == ValueError else "Invalid Distillery bundle",
            )
        with tx() as s:
            need(not s.get("datasets", d["id"], False), "Already imported or withdrawn")
            p = root / d["id"]
            p.mkdir(exist_ok=True)
            (p / "original.zip").write_bytes(raw)
            for k, v in items.items():
                (p / k).write_bytes(v)
            return s.put("datasets", dict(**d, valid=True, created=now()))

    @app.post("/api/withdraw/{i}")
    def withdraw(i: str):
        with tx() as s:
            d = s.get("datasets", i)
            d["valid"] = False
            s.put("datasets", d)
            for j in s.all("jobs"):
                if j["spec"].get("data") == i:
                    j["status"] = "withdrawn"
                    s.put("jobs", j)
                    for x in s.all("registry"):
                        if x["job"] == j["id"]:
                            select(s, x["id"], None)
            return True

    @app.post("/api/pair")
    def code():
        c = token()
        with tx() as s:
            s.put(
                "pair",
                {"id": "pending", "digest": sha(c.encode()), "until": now() + 300},
            )
        return {"code": c}

    @app.post("/worker/pair")
    def pair(q: Pair):
        with tx() as s:
            p = s.get("pair", "pending", False)
            need(
                p
                and p["until"] > now()
                and secrets.compare_digest(sha(q.code.encode()), p["digest"]),
                "Expired or invalid code",
                403,
            )
            p["until"] = 0
            s.put("pair", p)
            key = token()
            s.put(
                "workers",
                {"name": q.name, "id": sha(key.encode()), "seen": 0, "revoked": False},
            )
            return {"key": key}

    @app.post("/api/revoke/{i}")
    def revoke(i: str):
        with tx() as s:
            w = s.get("workers", i)
            w["revoked"] = True
            s.put("workers", w)
            for j in s.all("jobs"):
                if j.get("worker") == i and j["status"] in ACTIVE:
                    j["until"] = 0
                    s.put("jobs", j)
            return True

    @app.post("/api/recover")
    def recover(q: Recovery):
        with tx() as s:
            need(
                any(
                    not w["revoked"] and q.target() in w.get("targets", [])
                    for w in s.all("workers")
                ),
                "Register matching files on a worker first",
            )
            return s.put(
                "jobs",
                {
                    "id": secrets.token_hex(12),
                    "spec": q.model_dump(),
                    "estimate": 0,
                    "created": now(),
                    "status": "queued",
                    "command": "run",
                    "metrics": {},
                },
            )

    @app.post("/api/jobs")
    def submit(q: Job):
        with tx() as s:
            d = s.get("datasets", q.data)
            need(
                d["valid"] and d["eval"] > 0,
                "Require active training and evaluation splits",
            )
            return s.put(
                "jobs",
                {
                    "id": secrets.token_hex(12),
                    "spec": q.model_dump(),
                    "estimate": q.estimate(),
                    "created": now(),
                    "status": "queued",
                    "command": "run",
                    "metrics": {},
                },
            )

    @app.post("/api/jobs/{i}/{action}")
    def control(i: str, action: str):
        with tx() as s:
            j = s.get("jobs", i)
            st = public(j)["status"]
            if action == "cancel":
                need(st not in ("done", "withdrawn", "cancelled"))
                j.update(status="cancelled")
            elif action == "resume" and st in ("sleeping", "interrupted"):
                need(
                    not s.get("workers", j["worker"])["revoked"],
                    "Worker revoked; start a new run",
                )
                j.update(status="queued", command="run", pinned=j["worker"])
            else:
                need(
                    st in ("running", "paused")
                    and action in ("resume", "pause", "hibernate", "checkpoint")
                )
                j["command"] = "run" if action == "resume" else action
            return public(s.put("jobs", j))

    @app.post("/worker/poll")
    def poll(r: Request, q: Poll):
        with tx() as s:
            w = s.auth(r)
            w.update(q.model_dump(), seen=now())
            s.put("workers", w)
            jobs = s.all("jobs")
            if not q.ready or any(
                j.get("worker") == w["id"] and j["status"] in ACTIVE for j in jobs
            ):
                return {}
            for j in jobs:
                a = j["spec"]
                if j["status"] != "queued" or j.get("pinned", w["id"]) != w["id"]:
                    continue
                if recovering(a):
                    if Recovery.model_validate(a).target() not in [
                        t.model_dump() for t in q.targets
                    ]:
                        continue
                    checks = {}
                else:
                    d = s.get("datasets", a["data"])
                    if not d["valid"]:
                        continue
                    checks = d["checks"]
                    if (
                        a["model"] != "tiny"
                        and a["model"] + "@" + a["revision"] not in q.staged
                    ):
                        continue
                    if (
                        a["model"] not in q.models
                        or (a["method"] == "qlora" and not q.qlora)
                        or (a["gguf"] and not q.gguf)
                    ):
                        continue
                j.update(
                    worker=w["id"], status="running", until=now() + LEASE, lease=token()
                )
                s.put("jobs", j)
                return {
                    "id": j["id"],
                    "lease": j["lease"],
                    "spec": a,
                    "checks": checks,
                    "resume": "pinned" in j,
                }
            return {}

    @app.get("/worker/{i}/file/{name}")
    def fetch(r: Request, i: str, name: str):
        with tx() as s:
            j = s.assigned(r, i)
            need(not recovering(j["spec"]) and name in FILES, "Unavailable", 404)
            return FileResponse(root / j["spec"]["data"] / name)

    @app.post("/worker/{i}/tick")
    def tick(r: Request, i: str, q: Tick):
        safe_numbers(q.metrics)
        with tx() as s:
            j = s.assigned(r, i)
            j.update(status=q.status, note=q.note)
            w = s.get("workers", j["worker"])
            for k in ("used_gb", "busy_pct", "temp_c", "watts", "disk_gb", "ram_gb"):
                if k in q.metrics:
                    w["hardware"][k] = q.metrics[k]
            s.put("workers", w)
            if q.metrics and q.metrics != j["metrics"]:
                j["metrics"] = q.metrics
                s.db.execute(
                    "INSERT INTO points VALUES (?,?,?)",
                    (i, now(), encode(q.metrics).decode()),
                )
            if q.status == "uploading":
                j["command"] = "run"
            if j["command"] == "checkpoint" and q.note == "saved":
                j["command"] = "run"
            s.put("jobs", j)
            return {"command": j["command"]}

    @app.get("/api/points/{i}")
    def points(i: str):
        with tx() as s:
            return [
                dict(json.loads(v), time=t)
                for t, v in s.db.execute(
                    "SELECT time,payload FROM points WHERE job=? ORDER BY rowid DESC LIMIT 600",
                    (i,),
                )
            ][::-1]

    @app.post("/worker/{i}/begin")
    def begin(r: Request, i: str, q: Upload):
        with tx() as s:
            j = s.assigned(r, i)
            p = root / (j["id"] + ".part")
            if j.get("upload") != q.model_dump() or not p.exists():
                p.write_bytes(b"")
            j.update(upload=q.model_dump(), status="uploading")
            s.put("jobs", j)
            return {"offset": p.stat().st_size}

    @app.post("/worker/{i}/chunk")
    async def chunk(r: Request, i: str, offset: int):
        b = await r.body()
        with tx() as s:
            j = s.assigned(r, i)
            p = root / (j["id"] + ".part")
            need(
                "upload" in j
                and p.stat().st_size == offset
                and 0 < len(b) <= CHUNK
                and offset + len(b) <= j["upload"]["size"]
            )
            with p.open("ab") as f:
                f.write(b)
            return {"offset": offset + len(b)}

    @app.post("/worker/{i}/finish")
    def finish(r: Request, i: str):
        with tx() as s:
            j = s.assigned(r, i)
            p = root / (j["id"] + ".part")
            need("upload" in j and p.stat().st_size == j["upload"]["size"])
            with p.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            if digest != j["upload"]["digest"]:
                p.write_bytes(b"")
                raise HTTPException(409, "Digest mismatch; retry")
            try:
                if recovering(j["spec"]):
                    answers = []
                    j["metrics"]["residual_reduction_pct"] = check_recovery(
                        p, j["spec"]
                    )
                else:
                    answers = review_archive(
                        p, j, rows((root / j["spec"]["data"] / FILES[1]).read_bytes())
                    )
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                IndexError,
                OSError,
                zipfile.BadZipFile,
                RuntimeError,
                OverflowError,
            ):
                raise HTTPException(400, "Invalid artifact")
            p.replace(root / (i + ".zip"))
            j.update(status="done", digest=digest, answers=answers, ended=now())
            s.put("jobs", j)
            return {"digest": digest}

    @app.get("/api/export/{i}")
    def download(i: str):
        with tx() as s:
            j = s.get("jobs", i)
            need(
                j["status"] == "done" and (j.get("revealed") or recovering(j["spec"])),
                "Complete review first",
            )
            return FileResponse(root / (i + ".zip"), filename="forge-" + i + ".zip")

    @app.get("/api/review/{i}")
    def review(i: str):
        with tx() as s:
            j = s.get("jobs", i)
            need(j["status"] == "done" and not recovering(j["spec"]))
            if j.get("revealed"):
                return j["answers"]
            return [{k: v for k, v in a.items() if k != "order"} for a in j["answers"]]

    @app.post("/api/vote/{i}")
    def vote(i: str, q: Vote):
        with tx() as s:
            j = s.get("jobs", i)
            need(
                j["status"] == "done"
                and not j.get("revealed")
                and 0 <= q.index < len(j["answers"])
            )
            j["answers"][q.index].update(choice=q.choice, comment=q.comment)
            j["revealed"] = all("choice" in a for a in j["answers"])
            s.put("jobs", j)
            return j["revealed"]

    def select(s, key, i):
        s.put("history", {"id": token(), "model": key, "job": i, "time": now()})
        return s.put("registry", {"id": key, "job": i})

    @app.post("/api/select/{i}")
    def choose(i: str):
        with tx() as s:
            j = s.get("jobs", i)
            need(j["status"] == "done" and j.get("revealed"), "Review first")
            key = j["spec"]["model"] + "@" + j["spec"]["revision"]
            current = s.get("registry", key, False)
            return select(s, key, None if current and current["job"] == i else i)

    return app


def factory():
    return create(os.environ["FORGE_DATA"], os.environ["OWNER_PASSWORD"])
