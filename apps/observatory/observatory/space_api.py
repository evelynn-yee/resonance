"""Space management is owner-only. A separate capability can only read private reply context."""
from fastapi import APIRouter, Depends, Request

from . import card_models, context, identities, library, reconsider, rejections, spaces, understanding


def install(app, root, guard, shared):
    base = "/api/v1/spaces"
    owner = APIRouter(prefix=base, dependencies=[Depends(guard)])

    @app.get(base)
    def directory():
        return spaces.registry(root)

    @owner.post("")
    def create(item: spaces.Agent):
        return spaces.create(root, item.agent)

    def local(sid: str):
        return spaces.lookup(root, sid)

    @app.get(base + "/{sid}/cards")
    def index(store=Depends(local)):
        with store.connection() as db:
            db.execute("BEGIN")
            data = understanding.attach(db, library.snapshot(db))
            data["sources"] = [s for s in data["sources"] if s["grant_id"]]
            data['reconsider'] = reconsider.reviews(db, data)
            return dict(data, reflection=understanding.cycle(db, data), pipeline=card_models.settings(db), identities=spaces.identities(db),
                        agent=spaces.agent_id(db), profile=None, blocked="Use space models.")

    @app.get(base + "/{sid}/cards/rejections")
    def rejected(store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN')
            return dict(limit=rejections.LIMIT, groups=rejections.listing(db, library.snapshot(db)))

    @owner.post("/{sid}/cards/rejections/clear")
    def clear_rejected(store=Depends(local)):
        with store.connection() as db:
            db.execute('DELETE FROM rejected_inputs')
        return dict(state='cleared')

    @owner.post("/{sid}/cards/identities")
    def identity(item: spaces.Identity, store=Depends(local)):
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return spaces.identify(db, item)

    @app.get(base + "/{sid}/cards/links")
    def links(sid: str, store=Depends(local)):
        return identities.listing(root, sid)

    @owner.post("/{sid}/cards/links")
    def link(sid: str, item: identities.Link):
        return identities.link(root, sid, item)

    @owner.post("/{sid}/cards/links/remove")
    def unlink(sid: str, item: identities.Unlink, store=Depends(local)):
        return identities.unlink(root, sid, item)

    @owner.post("/resolve")
    def resolve(item: identities.Conversation):
        result = identities.resolve(root, item)
        return result.public() if result else None

    @owner.post("/{sid}/cards/{key}/memory")
    def memory(key: int, item: spaces.Memory, store=Depends(local)):
        return spaces.remember(store, key, item)

    @owner.post("/{sid}/cards/{key}/observations")
    def observe(key: int, item: spaces.Observation, store=Depends(local)):
        return spaces.remember(store, key, item)

    @owner.post("/{sid}/cards/{key}/reconsider/{uid}")
    def reconsider_prior(key: int, uid: int, item: reconsider.Request, store=Depends(local)):
        return reconsider.run(store, key, uid, item)

    @owner.post("/{sid}/cards/{key}/reconsider/{uid}/resolve")
    def resolve_prior(key: int, uid: int, item: reconsider.Resolve, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            reconsider.resolve(db, key, uid, item)

    @owner.post("/{sid}/cards/{key}/access")
    def permission(key: int, item: context.Access, store=Depends(local)):
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return context.access(db, key, item.action)

    @owner.post("/{sid}/cards/preview")
    def preview(item: context.Query, store=Depends(local)):
        with store.connection() as db:
            db.execute("BEGIN")
            return context.project(db, item)

    @app.post("/api/v1/context")
    def retrieve(request: Request, item: context.Query):
        return context.read(root, request.headers.get("Authorization", ""), item)

    owner.include_router(shared(local, scoped=True), prefix="/{sid}/cards")
    app.include_router(owner)
