"""Exercise the actual local reader with invented accounts and a loopback provider."""
import os
import secrets
from observatory import identity_reader, linked

UNIFIED = os.environ.get('TEST_UNIFIED') == '1'
MODE = 'unified' if UNIFIED else 'synthetic-identity'


def serve(grant):
    return linked.reader(grant) if UNIFIED else identity_reader.reader(grant)


class ProbeReader(linked.LinkedReader):
    def __init__(self, root):
        super().__init__(root, 'studio', secrets.token_hex(32), unified=True)
        self.results = []

    def project(self, query):
        result = super().project(query)
        self.results.append((query, result))
        return result
