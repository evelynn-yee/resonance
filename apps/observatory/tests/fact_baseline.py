"""Pre-index experiment. Synthetic reports only; not shipped in the reader."""
import hashlib
import math
from collections import OrderedDict
from observatory import semantic, linked
from observatory.linked import candidates, choose, library, spaces, words


class Model(semantic.Semantic):
    def __init__(self, *args):
        super().__init__(*args)
        self.cache = OrderedDict()

    def best(self, cue, values, deadline):
        if values and len(values) <= 128:
            return self.bounded(lambda: self.rank(cue, values), deadline)

    def rank(self, cue, values):
        # Cache only normalized document vectors by content digest. Eligibility is
        # rebuilt from current cards every time, never from this cache.
        keys = {hashlib.sha256(v.encode()).digest(): v for v in values}
        missing = [k for k in keys if k not in self.cache]
        if len(missing) > 8:
            # Warm a bounded batch; do not compare an incomplete candidate set.
            batch = missing[:8]
            result = self.embed([keys[k] for k in batch])
            query = None
        else:
            batch = missing
            query, *result = self.embed([cue] + [keys[k] for k in batch])
        for k in keys:
            if k in self.cache:
                self.cache.move_to_end(k)
        for k, vector in zip(batch, result, strict=True):
            self.cache[k] = vector
        while len(self.cache) > 512:
            self.cache.popitem(last=False)
        if query is None:
            return None
        if any(len(self.cache[k]) != len(query) for k in keys):
            self.cache.clear()
            return None
        scores = sorted(((math.sumprod(query, self.cache[k]), v) for k, v in keys.items()), reverse=True)
        best, value = scores[0]
        if best >= .56 and (len(scores) == 1 or best - scores[1][0] >= .055):
            return value


class Reader(linked.LinkedReader):
    def lookup(self, store, match, cue, deadline):
        def current():
            with store.connection() as db:
                db.execute('BEGIN')
                return candidates(library.snapshot(db), match, cue, spaces.identities(db))

        ranked, handle = current()
        facts = choose(ranked, handle)
        if self.semantic and len(facts) < 4 and words(cue) and '@' not in cue:
            values = [v for _, _, _, field, v, extra, _ in ranked if not extra and field != 'preferred_name']
            if values and any(not row[0] and row[3] != 'preferred_name' for row in ranked):
                best = self.semantic.best(cue, values, deadline)
                # Never hold a DB transaction during model I/O. Re-read even on timeout.
                fresh = current()
                facts = choose(*fresh, best if fresh == (ranked, handle) else None)
        return facts
