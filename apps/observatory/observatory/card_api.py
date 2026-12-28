"""Owner routes. No intake credentials or agent impersonation."""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from . import card_models, interpret, library, understanding
from .operator_api import checked
from .policy import Candidate, Sample
from .processor import Reject, Verified, now


def install(app, processor, guard):
    store = processor.store
    router = APIRouter(prefix="/api/v1/cards", dependencies=[Depends(guard)])

    @contextmanager
    def writing():
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @app.get("/cards", include_in_schema=False)
    def page():
        return FileResponse(Path(__file__).with_name("cards.html"),
                            headers={"Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'"})

    @app.get("/api/v1/cards")
    def index():
        with store.connection() as db:
            db.execute("BEGIN")
            data = understanding.attach(db, library.snapshot(db))
            data["pipeline"] = card_models.settings(db)
            active, paused = db.execute("SELECT active,paused FROM runtime").fetchone()
            data.update(profile=None, blocked=paused or "Activate a JSON Schema profile on the dashboard.")
            if active and not paused:
                try:
                    p = checked(store, active)
                    if p.mode == "schema":
                        data.update(profile=dict(revision=active, model=p.model, url=p.url), blocked=None)
                except Reject as exc:
                    data["blocked"] = exc.reason
            return data

    @router.post("")
    def create(item: library.NewCard):
        with writing() as db:
            return {"id": library.ensure(db, item)}

    @router.post("/{key}/edit")
    def change(key: int, item: library.Edit):
        with writing() as db:
            library.edit(db, key, item)

    @router.post("/{key}/understand")
    def understand(key: int, item: understanding.Request):
        return understanding.run(store, key, item)

    @router.post("/{key}/understand/{uid}")
    def review(key: int, uid: int, item: understanding.Review):
        with writing() as db:
            understanding.review(db, key, uid, item)

    @router.post("/{key}/bind/{job}")
    def bind(key: int, job: str):
        with writing() as db:
            library.bind(db, key, job)

    @router.post("/{key}/withdraw/{grant}")
    def revoke(key: int, grant: str):
        with writing() as db:
            library.source(db, library.target(db, key), grant)
            db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))

    @router.post("/{key}/interpret")
    def suggest(key: int, item: interpret.Run):
        return interpret.run(store, key, item)

    @router.post("/models")
    def models(item: card_models.Configure):
        with writing() as db:
            card_models.configure(db, item)

    @router.post("/{key}/route")
    def route(key: int, item: interpret.Run):
        return interpret.run(store, key, item, tiered=True)

    @router.post("/{key}/dismiss/{rid}")
    def dismiss(key: int, rid: int):
        with writing() as db:
            library.pending(db, key, rid, dismiss=True)
            db.execute("UPDATE readings SET state='dismissed',reviewed=? WHERE id=?", (now(), rid))

    @router.post("/demo")
    def demo():
        # Fixed, invented submissions only. Never assign an owner's existing records.
        observer = "demo-" + uuid4().hex[:8]
        for kind, text in (("soul", "I want to learn mapmaking."), ("person", "Call me Kit."),
                           ("relationship", "You are my mentor.")):
            item = Candidate(scope="synthetic", authorized=True, veto=False, case=None,
                             origin="self" if kind == "soul" else "user",
                             event_id=uuid4().hex, candidate_id="demo")
            job = processor.submit(item, sample=Sample(evidence=text, mock_response=""),
                                   verified=Verified.REMEMBER)
            with writing() as db:
                key = library.ensure(db, library.NewCard(observer=observer, kind=kind,
                                     subject=observer if kind == "soul" else "kit"))
                library.bind(db, key, job)
                if kind == "soul":
                    first = key
        return {"id": first}

    app.include_router(router)
