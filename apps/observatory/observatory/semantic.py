"""Batch embeddings for the memory worker and bounded single-cue queries for recall."""
import json
import math
import threading
import time
from concurrent.futures import Future

import httpx

from . import diagnostics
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
    def __init__(self, profile, budget_ms=100, *, key, revision, context=None, timeout):
        if not 1 <= budget_ms <= 150:
            raise ValueError('Embedding budget must be 1–150 ms')
        self.profile = profile
        self._origin = profile.url
        self._context = context  # Optional conservative per-input UTF-8 byte budget.
        self._timeout = timeout
        self.budget = budget_ms / 1000
        self.gate = threading.Lock()
        self.retry = 0
        if not key or not revision:
            raise ValueError('Expected a credential and embedding revision')
        self.revision = revision
        headers = {'Authorization': 'Bearer ' + key}
        self.client = httpx.Client(headers=headers, trust_env=False, follow_redirects=False, timeout=self._timeout)

    def embed(self, texts):
        if self.profile.url != self._origin:
            raise ValueError('Embedding origin changed')
        if self._context is not None and any(len(text.encode()) > self._context for text in texts):
            raise ValueError('Embedding context exceeded')
        body = dict(input=texts, model=self.profile.model)
        data = diagnostics.measured('embedding', lambda: self._request(body))
        return vectors(data, self.profile.model, len(texts))

    def _request(self, body):
        with self.client.stream('POST', self._origin + '/v1/embeddings', json=body) as r:
            if r.status_code != 200:
                raise ValueError('embedding service unavailable')
            raw = bytearray()
            for block in r.iter_bytes():
                if len(raw) + len(block) > 2_000_000:
                    raise ValueError('oversize embeddings')
                raw.extend(block)
        return json.loads(raw, object_pairs_hook=_unique)

    def query(self, cue, deadline):
        # Socket timeouts alone cannot bound DNS, streaming or JSON parsing.
        # One in-flight worker, no backlog; late results never reach this turn.
        end = min(deadline, time.monotonic() + self.budget)
        if (time.monotonic() >= end
                or time.monotonic() < self.retry or not self.gate.acquire(False)):
            return None
        done = Future()

        def work():
            try:
                result = self.embed([cue])[0]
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
