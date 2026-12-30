"""Owner-only directory. Identity changes do not create or edit card evidence."""
from fastapi import APIRouter, Depends

from . import identities, spaces


def install(app, root, guard):
    owner = APIRouter(prefix='/api/v1/spaces', dependencies=[Depends(guard)])

    def local(sid: str):
        return spaces.lookup(root, sid)

    @owner.get('')
    def directory():
        return spaces.registry(root)

    @owner.post('')
    def create(item: spaces.Agent):
        return spaces.create(root, item.agent)

    @owner.post('/{sid}/identities')
    def identity(item: spaces.Identity, store=Depends(local)):
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            spaces.identify(db, item)
            return {'people': spaces.identities(db)}

    @owner.get('/{sid}/links')
    def links(sid: str, store=Depends(local)):
        return identities.listing(root, sid)

    @owner.post('/{sid}/links')
    def link(sid: str, item: identities.Link):
        return identities.link(root, sid, item)

    @owner.post('/{sid}/links/remove')
    def unlink(sid: str, item: identities.Unlink, store=Depends(local)):
        return identities.unlink(root, sid, item)

    @owner.post('/resolve')
    def resolve(item: identities.Conversation):
        result = identities.resolve(root, item)
        return result.public() if result else None

    app.include_router(owner)
