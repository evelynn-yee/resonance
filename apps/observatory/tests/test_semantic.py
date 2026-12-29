import threading
import time
import unittest
from unittest.mock import patch

import fact_baseline
import test_linked
from observatory import semantic, library, llama


class Hybrid(unittest.TestCase):
    def setUp(self):
        self.env = test_linked.Linked()
        self.env.setUp()
        self.addCleanup(self.env.doCleanups)
        self.env.report('paper maps')
        self.env.report('orchids', field='interests')
        self.env.reader = fact_baseline.Reader(self.env.root, 'stage', 'a' * 64)
        self.model = fact_baseline.Model(llama.Profile(url='http://localhost', model='demo'), 40)
        self.addCleanup(self.model.client.close)
        self.env.reader.semantic = self.model
        self.get = lambda cue: [f['value'] for f in self.env.facts(cue)]

    def test_cache_and_eligibility(self):
        calls = []
        def run(texts):
            calls.append(texts)
            return [(1.,0.) if v == 'paper maps' else (0.,1.) for v in texts]
        self.model.embed = run
        self.assertEqual(self.get('blooms'), ['orchids'])
        self.assertEqual(self.get('flowers'), ['orchids'])
        self.assertEqual(calls[-1], ['flowers'])
        self.assertEqual(self.get('paper blooms'), ['paper maps', 'orchids'])
        self.assertFalse(self.get('@Nobody flowers'))
        self.assertFalse(self.env.facts('flowers', sender=dict(self.env.web, external_id='unknown')))
        self.assertEqual(len(calls), 3)

    def test_timeout_busy_and_cooldown(self):
        release = threading.Event()
        def stall(texts):
            release.wait(2)
            return [(1.,0.)] * len(texts)
        with patch.object(self.model,'embed',side_effect=stall) as call:
            try:
                t = time.monotonic()
                self.assertEqual(self.get('paper'), ['paper maps'])
                self.assertLess(time.monotonic()-t, .25)
                self.assertEqual(self.get('paper'), ['paper maps'])
                self.assertEqual(call.call_count,1)
            finally:
                release.set()

    def test_down_and_ambiguous(self):
        self.model.embed = lambda texts: [(1.,0.)] * len(texts)
        self.assertFalse(self.get('flowers'))
        with patch.object(self.model,'embed',side_effect=ConnectionError):
            self.assertEqual(self.get('maps'), ['paper maps'])
            self.assertGreater(self.model.retry, time.monotonic())

    def test_correction_mid_request(self):
        def edit(texts):
            with self.env.store.connection() as db:
                f = db.execute('SELECT id,fact FROM changes ORDER BY id').fetchone()
                library.edit(db, self.env.key, library.Edit(fact=f['fact'],field='preferences',previous=f['id'],value='atlases'))
            return [(0.,1.) if v == 'orchids' else (1.,0.) for v in texts]
        self.model.embed = edit
        self.assertFalse(self.get('paper'))

    def test_invalid_vectors(self):
        for v in ([0,0], [float('nan'),1], [True,1], [1], ['1',2]):
            with self.assertRaises(ValueError):
                semantic.vectors(dict(model='m',data=[dict(index=0,embedding=v)]),'m',1)
