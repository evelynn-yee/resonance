"""Consecutive hybrid dreams with an offline transport and real SQLite commits."""
import json
import os
from unittest.mock import patch

from observatory import dreaming, incremental, learning, llama, memory_worker, memory_store, verify
from test_memory_first import Setup, Script


class Budget(Setup):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, clear=True, LLAMA_ORIGIN='http://localhost'))
        self.profile = llama.Profile(url='http://localhost', model='local', context=16384)
        self.submit('reading')
        self.arrivals = []
        self.queries = []
        self.start(100)

    def submit(self, prefix, count=1):
        for i in range(count):
            self.assertTrue(self.put(f'{prefix}{i}', f'{prefix} drawing {i}'))
        self.drain()

    def drain(self):
        intake = learning.Worker(self.store, Script(), self.model)
        while intake.step():
            pass

    def start(self, limit, *, reuse=True):
        args = dict(policy=incremental.Policy('route', 3, limit)) if reuse else dict(reflection_limit=limit)
        self.brain = memory_worker.models(self.profile, 'llama/local', hybrid=True, **args)
        self.brain.generate = self.respond
        self.worker = learning.Worker(self.store, self.brain, self.model, dream_interval=1)

    def respond(self, role, prompt, data, schema):
        keys = schema['properties']
        if 'salience' in keys:
            return '{"salience":40,"redundant":false}'
        self.queries.append((data, keys))
        if self.arrivals:
            name = self.arrivals.pop()
            self.assertTrue(self.put(name, 'New topic'))
        if 'citations' in keys:
            return json.dumps(dict(value='One drawing.', citations=[data['items'][0]['id']]))
        if 'passages' in keys:
            return '{"passages":null}'
        if 'questions' in data:
            return json.dumps(dict.fromkeys(keys))
        raise AssertionError(keys)

    def test_foundation_edits_do_not_become_cached_evidence(self):
        from observatory import foundations
        self.submit('extra',32)  # two leaf batches per pass
        version = 0
        for tick, hits in enumerate((0,4,4,0),1):
            text = f'Seed canary {tick}'
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                foundations.save(db,foundations.Edit(subject='fern',kind='person',previous=version,
                                 fields={'context':text},themes=[]))
            self.assertEqual(dreaming.due(self.worker,tick),int(tick==1))
            self.assertEqual(self.brain.hits,hits)
            self.assertNotIn('Seed canary',str(self.queries))
            with self.store.connection() as db:
                state = foundations.describe(db,'fern','person')
                version = state['version']
                self.assertEqual(state['current'],{'context':[{'foundation':text}]})
        verify.verify(self.root)

    def test_warm_full_refresh_partial_invalidation_and_cold_only(self):
        self.submit('extra', 33)
        for tick, hits in enumerate((0, 4, 4, 0), 1):
            self.queries.clear()
            self.assertEqual(dreaming.due(self.worker, tick), int(tick == 1))
            self.assertEqual(self.brain.hits, hits)
            self.assertEqual(self.brain.calls, 6-hits)
            self.assertEqual(len(self.queries), self.brain.calls)
        self.submit('another')
        self.assertEqual(dreaming.due(self.worker, 5), 1)
        self.assertEqual(self.brain.hits, 2)
        memory_store.withdraw(self.store, 'reading0')
        self.assertEqual(dreaming.due(self.worker, 6), 1)
        self.assertFalse(self.brain.hits)
        self.start(10, reuse=False)
        for tick in (7, 8):
            self.assertEqual(dreaming.due(self.worker, tick), 0)
            self.assertFalse(self.brain._previous)
            self.assertEqual(self.brain.calls, 6)
        verify.verify(self.root)

    def test_reject_before_score_or_mid_cycle_and_no_unattended_retry(self):
        self.submit('extra', 33)
        for limit in (3, 5):
            self.queries.clear()
            self.start(limit, reuse=False)
            with patch.object(self.brain, 'score', wraps=self.brain.score) as score:
                with self.assertRaises(incremental.DreamBudgetExceeded):
                    dreaming.due(self.worker, 1)
                if limit == 3:
                    score.assert_not_called()
            self.assertEqual(dreaming.due(self.worker, 2000), 0)
            self.assertEqual(len(self.queries), 0 if limit == 3 else 5)
            self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'), [(0,)])
            self.assertFalse(self.rows("SELECT id FROM memories WHERE kind='card'"))
            self.assertFalse(self.brain._previous)

    def test_requested_arrival_requires_drain_and_shared_budget(self):
        with self.store.connection() as db:
            db.execute("UPDATE notebook SET dream_request='requested'")
        self.arrivals.append('new')
        with self.assertRaises(dreaming.SourceRace):
            dreaming.due(self.worker, 1)
        self.assertEqual(self.rows('SELECT dream_request FROM notebook'), [('requested',)])
        self.assertEqual(dreaming.due(self.worker, 11), 0)  # pending intake
        self.drain()
        self.assertEqual(dreaming.due(self.worker, 11), 1)
        self.assertEqual(self.brain.calls, 3)
        self.assertEqual(self.rows('SELECT dream_request FROM notebook'), [(None,)])
        self.assertIsNone(self.brain.deferred)
        self.assertFalse(self.brain.blocked)
        self.assertEqual(self.rows('SELECT failure FROM dream_runs ORDER BY id'), [('SourceRace',),(None,)])
        self.assertEqual(len(json.loads(self.rows("SELECT body FROM memories WHERE kind='card'")[0][0])['inputs']),2)

    def test_cancelled_owner_request_never_resumes(self):
        with self.store.connection() as db:
            db.execute("UPDATE notebook SET dream_request='old'")
        self.arrivals.append('arrival')
        with self.assertRaises(dreaming.SourceRace):
            dreaming.due(self.worker, 1)
        self.drain()
        with self.store.connection() as db:
            db.execute('UPDATE notebook SET dream_request=NULL')
        self.assertEqual(dreaming.due(self.worker, 60), 0)
        self.assertEqual(len(self.queries), 1)

    def test_shared_limit_stops_retry_before_first_overrun(self):
        self.start(2, reuse=False)
        self.arrivals.append('new')
        with self.assertRaises(dreaming.SourceRace):
            dreaming.due(self.worker, 1)
        self.drain()
        self.assertEqual(dreaming.due(self.worker, 10), 0)
        with self.assertRaises(incremental.DreamBudgetExceeded):
            dreaming.due(self.worker, 11)
        self.assertEqual(len(self.queries), 1)
        self.assertEqual(dreaming.due(self.worker, 999), 0)
        self.assertIsNone(self.brain.deferred)

    def test_contention_is_bounded(self):
        self.arrivals.extend(['one','two','three'])
        for tick in (1, 11, 31):
            self.assertEqual(dreaming.due(self.worker, tick-1), 0)
            with self.assertRaises(dreaming.SourceRace):
                dreaming.due(self.worker, tick)
            self.drain()
        self.assertEqual(dreaming.due(self.worker, 1000), 0)
        self.assertTrue(self.brain.blocked)
        self.assertEqual(len(self.queries), 3)
        self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'), [(0,)])
