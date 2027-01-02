"""Record requests to the real notebook reader in disposable channel tests."""
import secrets

from observatory import linked


class ProbeReader(linked.LinkedReader):
    def __init__(self, root):
        super().__init__(root, 'studio', secrets.token_hex(32), unified=True)
        self.results = []

    def project(self, query):
        result = super().project(query)
        self.results.append((query, result))
        return result
