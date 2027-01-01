"""Offline stress test, not a model evaluation. PYTHONPATH=. python -B tests/dream_scale.py

Use scripted responders and deterministic vectors. All first-level batches
return notes, even on fields subsequently marked unknown. This deliberately
exercises recursive reduction, not a forecast of typical provider usage.
"""
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import tempfile
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from observatory import (dreaming, incremental, learning, llama, memory_inference as mi, memory_models as mm,
                         memory_store as ms, recall, spaces, storage, verify)


class Vectors:
    profile = SimpleNamespace(model='offline-rehearsal')

    def embed(self, texts):
        return [[v-128 for v in hashlib.sha256(text.encode()).digest()] for text in texts]


class Replies:
    def __init__(self):
        self.counts = Counter()

    def __call__(self, role, prompt, payload, schema):
        keys = schema['properties']
        if 'salience' in keys:
            assert role.model == 'score'
            self.counts['score'] += 1
            return '{"salience":25,"redundant":false}'
        assert role.model == 'dream'
        if 'citations' in keys or 'passages' in keys:
            group = payload.get('items', payload.get('notes'))
            ids = mm._ids(group)
            if 'passages' in keys:
                self.counts['draft'] += 1
                return json.dumps(dict(passages=[dict(value='I walked, but also cycled.',
                                                      citations=[min(ids), max(ids)])]))
            assert mm.REDUCE_FIELD in prompt or mm.OPEN_REDUCE in prompt
            self.counts['merge' if 'notes' in payload else 'leaf'] += 1
            return json.dumps(dict(value='Working note.', citations=sorted({min(ids), max(ids)})))
        if 'questions' in payload:
            self.counts['foundation'] += 1
            return json.dumps(dict.fromkeys(keys))
        if 'groups' in keys:
            self.counts['organize'] += 1
            return '{"groups":[{"title":"Travel choices","members":[1]}]}'
        if 'selected' in keys:
            self.counts['select'] += 1
            return '{"selected":[1]}'
        if 'field' in keys:
            self.counts['file'] += 1
            return '{"field":"observed_patterns"}'
        if 'evidence' in keys:
            self.counts['screen'] += 1
            if keys['evidence']['type'] == 'boolean':
                return json.dumps(dict(evidence=payload['field'] == 'observed_patterns'))
            return '{"evidence":"insufficient"}'
        if 'events' in keys:
            self.counts['events'] += 1
            return '{"events":"multiple"}'
        assert 'verdict' in keys
        if mm.VERIFY_INSIGHT in prompt:
            self.counts['audit'] += 1
            a, b = payload['items']
            assert 'walked' in a['value'] and 'cycled' in b['value']
        else:
            self.counts['omissions'] += 1
        return '{"verdict":"supported"}'


def exercise(base, n, *, hybrid=False, reuse=False):
    root = storage.Store(base/'cfg', base/'data')
    root.start()
    sid = spaces.create(root, 'willow')['id']
    store = spaces.lookup(root, sid)
    # Isolate consolidation cost. Like recall_scale, seed accepted readings
    # directly; no fabricated input goes through the real intake path.
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        for i in range(n):
            event = f'walk-{i}'
            text = f'I walked on trip {i}.' if i < n-1 else 'I cycled instead.'
            stamp = (date(2025, 1, 1)+timedelta(days=i//16)).isoformat()+'T12:00:00+00:00'
            digest = hashlib.sha256(json.dumps(['willow','self','synthetic',text,None]).encode()).hexdigest()
            db.execute("""INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,state)
                          VALUES(?,'willow','self','synthetic',?,?,?,'kept')""", (event,stamp,text,digest))
            db.execute("""INSERT INTO memories(subject,perspective,kind,event,body,created,state)
                          VALUES('willow','self','interpretation',?,?,?,'current')""", (event,text,stamp))
            ms.Vector.make(Vectors(), Vectors().embed([text])[0]).save(db, i+1)
        db.commit()
    replies = Replies()
    role = mi.Interpreter(provider='llama', model='dream')
    profile = llama.Profile(url=os.environ['LLAMA_ORIGIN'], model='score')
    if reuse:
        models = incremental.Models(role, profile, reflector=role, generate=replies, hybrid=hybrid,
                                    policy=incremental.Policy('offline', 2, 10000))
    else:
        models = mm.Models(role, profile, reflector=role, generate=replies)
        models.hybrid = hybrid
    worker = learning.Worker(store, models, Vectors())
    start = time.monotonic()
    assert dreaming.consolidate(worker, clock=1) == 1
    elapsed = time.monotonic()-start
    assert replies.counts['score'] == n
    if n > mm.MAX_BATCH**2:
        assert replies.counts['merge'] > 0
    verify.verify(root)
    reopened = spaces.lookup(storage.Store(base/'cfg', base/'data'), sid)
    with reopened.connection() as db:
        card = json.loads(db.execute("SELECT body FROM memories WHERE kind='card' AND state='current'").fetchone()[0])
        assert card['inputs'] == list(range(1, n+1))
        slot = 'theme_01' if hybrid else 'observed_patterns'
        assert card['citations'] == {slot: [1,n]}
        if hybrid:
            assert card['journal'][0]['citations']==[1,n] and card['themes']=={slot:1}
        assert recall.card(db, 'willow', 'soul')[slot][0]['tentative'] == card['fields'][slot]
    comparison = {}
    if reuse:
        cold = models.calls
        assert cold == sum(replies.counts.values()) - n
        before = replies.counts.copy()
        assert dreaming.consolidate(worker, clock=2) == 0
        warm, hits = models.calls, models.hits
        assert not models.full and hits == before['leaf'] and warm <= cold
        assert (replies.counts - before)['leaf'] == 0
        assert dreaming.consolidate(worker, clock=3) == 0
        assert models.full and models.hits == 0
        comparison = dict(cold=cold, warm=warm, reused=hits, refresh=models.calls)
        verify.verify(root)
    # Even an uncited middle item must still be a dependency.
    ms.withdraw(reopened, f'walk-{n//2}')
    with reopened.connection() as db:
        assert not db.execute("SELECT 1 FROM memories WHERE kind='card' AND state='current'").fetchone()
    verify.verify(root)
    print(json.dumps(dict(n=n, seconds=round(elapsed, 3), calls=replies.counts, **comparison)), flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    with patch.dict(os.environ, LLAMA_ORIGIN='http://localhost:8080', clear=True):
        for size in (32, 33, 100, 500, 1000, 5000):
            with tempfile.TemporaryDirectory() as directory:
                exercise(Path(directory), size, hybrid='--hybrid' in sys.argv, reuse='--incremental' in sys.argv)
