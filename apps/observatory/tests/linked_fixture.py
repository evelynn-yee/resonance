"""Exercise the actual local reader with invented cards and a loopback provider."""
import os
import secrets
from observatory import identity_reader, linked, spaces

LINKED = os.environ.get('TEST_LINKED') == '1'


def serve(grant):
    return linked.reader(grant) if LINKED else identity_reader.reader(grant)


class ProbeReader(linked.LinkedReader):
    def __init__(self, root):
        super().__init__(root, 'studio', secrets.token_hex(32))
        self.results = []

    def project(self, query):
        result = super().project(query)
        self.results.append((query, result))
        return result


def insert(root, sid, partner):
    store = spaces.lookup(root, sid)
    with store.connection() as db:
        key = db.execute("SELECT id FROM library WHERE kind='person' AND subject=?", (partner,)).fetchone()[0]
    item = spaces.Memory(scope='synthetic', field='interests', experienced='2004-01-01', text='paper lapwing')
    result = spaces.remember(store, key, item)
    assert result['state'] == 'accepted'
