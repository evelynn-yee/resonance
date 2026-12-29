"""Read-only, short-lived identity lookup for disposable adapters. No card endpoint."""
import secrets

from pydantic import ValidationError

from . import identities
from .handoff import millis
from .private_reader import private_reader


class IdentityGrant:
    def __init__(self, root, harness, instance):
        self.root = root
        self.namespace = (harness, instance)
        self.token = secrets.token_hex(32)
        self.expires = millis() + 180_000

    def valid(self, header):
        return bool(self.token and millis() < self.expires and header.isascii()
                    and secrets.compare_digest(header, "Bearer " + self.token))

    def project(self, query):
        try:
            pair = identities.Conversation.model_validate(query)
        except ValidationError:
            return None
        if any((a.harness, a.instance) != self.namespace for a in (pair.observer, pair.sender)):
            return None
        match = identities.resolve(self.root, pair)
        return dict(scope=pair.model_dump(), expiresAt=min(self.expires, millis() + 1000),
                    match=match.public() if match else None)


def reader(grant):
    return private_reader(grant, "/synthetic/v1/identity", 4096)
