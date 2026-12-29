"""Optional one-result semantic expansion. Never stores cues or supplies evidence."""
import hashlib
import json
import math
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future

import httpx

from .llama import Profile
from .policy import _unique


def vectors(data, model, count):
    items = data['data']
    if data.get('model') != model or not isinstance(items, list) or len(items) != count:
        raise ValueError('embedding envelope')
    out = [None] * count
    for item in items:
        i, v = item['index'], item['embedding']
        if (type(i) is not int or not 0 <= i < count or out[i] is not None or not isinstance(v, list)
                or not 2 <= len(v) <= 4096 or any(type(x) not in (float, int) for x in v)):
            raise ValueError('invalid embedding')
        norm = math.hypot(*v)
        if not math.isfinite(norm) or not norm:
            raise ValueError('invalid norm')
        out[i] = tuple(x / norm for x in v)
    if len({len(v) for v in out}) != 1:
        raise ValueError('inconsistent dimensions')
    return out


class Semantic:
    def __init__(self, profile, budget_ms=100):
        if not 1 <= budget_ms <= 150:
            raise ValueError('Embedding budget must be 1–150 ms')
        self.profile = profile
        self.budget = budget_ms / 1000
        self.cache = OrderedDict()
        self.gate = threading.Lock()
        self.retry = 0
        headers = {}
        if os.getenv('LLAMA_KEY') and profile.url == os.getenv('LLAMA_KEY_ORIGIN'):
            headers['Authorization'] = 'Bearer ' + os.environ['LLAMA_KEY']
        self.client = httpx.Client(headers=headers, trust_env=False, follow_redirects=False, timeout=.25)

    def embed(self, texts):
        body = dict(input=texts, model=self.profile.model)
        with self.client.stream('POST', self.profile.url + '/v1/embeddings', json=body) as r:
            if r.status_code != 200:
                raise ValueError('embedding service unavailable')
            raw = bytearray()
            for block in r.iter_bytes():
                if len(raw) + len(block) > 2_000_000:
                    raise ValueError('oversize embeddings')
                raw.extend(block)
        return vectors(json.loads(raw, object_pairs_hook=_unique), self.profile.model, len(texts))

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

    def best(self, cue, values, deadline):
        # Socket timeouts alone cannot bound DNS, streaming or JSON parsing.
        # One in-flight worker, no backlog; late results never reach this turn.
        end = min(deadline, time.monotonic() + self.budget)
        if (not values or not cue.strip() or len(values) > 128 or time.monotonic() >= end
                or time.monotonic() < self.retry or not self.gate.acquire(False)):
            return None
        done = Future()

        def work():
            try:
                result = self.rank(cue, values)
            except Exception:
                self.retry = time.monotonic() + 5
                result = None
            finally:
                self.gate.release()
            done.set_result(result)

        try:
            threading.Thread(target=work, daemon=True).start()
        except RuntimeError:
            self.gate.release()
            return None
        try:
            result = done.result(timeout=max(0, end - time.monotonic()))
            return result if time.monotonic() <= end else None
        except TimeoutError:
            self.retry = time.monotonic() + 5
            return None


def configured():
    url = os.getenv('OBSERVATORY_EMBED_URL')
    if url:
        return Semantic(Profile(url=url, model=os.environ['OBSERVATORY_EMBED_MODEL']),
                        int(os.getenv('OBSERVATORY_EMBED_MS', '100')))
