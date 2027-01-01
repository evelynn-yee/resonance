"""Owner-only directory. Identity changes do not create or edit card evidence."""
from fastapi import APIRouter, Depends
from pydantic import ValidationError

from . import foundations, identities, spaces
from .processor import Reject


class FirstContact(spaces.Contact):
    person: foundations.Starting | None = None
    relationship: foundations.Starting | None = None


class Create(spaces.Agent):
    soul: foundations.Starting | None = None
    contact: FirstContact | None = None

    def start(self, root):
        # Validate every card before allocating directories or publishing an ID.
        contact, cards = None, []
        if self.contact:
            if self.contact.subject == self.agent:
                raise Reject(422, 'Choose a different ID for the contact.')
            contact = spaces.Identity(previous=0, **self.contact.model_dump(exclude={'person','relationship'}))
        for kind in ('soul','person','relationship'):
            seed = self.soul if kind == 'soul' else self.contact and getattr(self.contact, kind)
            if seed:
                try:
                    cards.append(foundations.Edit(subject=self.agent if kind=='soul' else contact.subject,
                                                  kind=kind, previous=0, **seed.model_dump()))
                except ValidationError:
                    raise Reject(422, f'Check the {kind} fields, theme labels and descriptions.') from None
        return spaces.create(root, self.agent, contact=contact, cards=cards)


def install(app, root, guard):
    owner = APIRouter(prefix='/api/v1/spaces', dependencies=[Depends(guard)])

    def local(sid: str):
        return spaces.lookup(root, sid)

    @owner.get('')
    def directory():
        return spaces.registry(root)

    @owner.get('/starting')
    def starting():
        return dict(slots=foundations.FOUNDATIONS, themes=len(foundations.THEMES))

    @owner.post('')
    def create(item: Create):
        return item.start(root)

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
