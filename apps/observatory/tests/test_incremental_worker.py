"""Synthetic integration of incremental reflection with durable notebook state."""
from model_fixture import models
import json
import unittest
from unittest.mock import patch

from observatory import (dreaming, incremental, learning, llama, memory_store as ms, recall, spaces, verify)
from test_memory_first import Setup, Script


class Integration(Setup):
    def setUp(self):
        super().setUp()
        self.profile = llama.Profile(url='http://localhost', model='scorer')
        self.queries = []
        self.start()
        self.submit('a', 34)

    def start(self, limit=200):
        self.brain = models(self.profile, 'llama/reflector', 'llama/reflector',
                            policy=incremental.Policy('test-route', 3, limit), generate=self.reply)
        self.worker = learning.Worker(self.store, self.brain, self.model, dream_interval=1)

    def submit(self, prefix, n, who='fern', replaces=None):
        for i in range(n):
            self.assertTrue(self.put(f'{prefix}{i}', f'{prefix} observation {i}', subject=who, replaces=replaces))
        intake = learning.Worker(self.store, Script(), self.model)
        while intake.step():
            pass

    def reply(self, role, prompt, payload, schema):
        keys = schema['properties']
        if 'salience' in keys:
            return '{"salience":25,"redundant":false}'
        self.queries.append(payload)
        if 'citations' in keys:
            if 'items' in payload:
                item = payload['items'][-1]
            else:
                note = payload['notes'][-1]
                item = {'value':note['value'], 'id':note['citations'][0]}
            return json.dumps(dict(value=item['value'], citations=[item['id']]))
        if 'passages' in keys:
            return '{"passages":null}'
        if 'questions' in payload:
            item = payload['notes'][-1]
            return json.dumps(dict.fromkeys(keys) | {'context': item})
        return '{"verdict":"supported"}'

    def card(self):
        with self.store.connection() as db:
            body = db.execute("SELECT body FROM memories WHERE subject='fern' AND kind='card' AND state='current'").fetchone()
            return (json.loads(body[0]) if body else None, recall.card(db, 'fern', 'person'))

    def request(self):
        with self.store.connection() as db:
            db.execute("UPDATE notebook SET dream_request='owner'")

    def test_multiple_cycles_forced_refresh_restart_and_expiry(self):
        snapshots = []
        for tick, expected in enumerate((0,4,4,0,4), 1):
            self.queries.clear()
            self.assertEqual(dreaming.due(self.worker,tick), int(tick==1))
            self.assertEqual(self.brain.hits, expected)
            self.assertEqual(len(self.queries), self.brain.calls)
            self.assertEqual(self.brain.full, not expected)
            snapshots.append(self.card())
        self.assertTrue(all(s == snapshots[0] for s in snapshots))
        self.assertEqual(snapshots[0][0]['citations'],{'context':[34]})
        self.assertIn('a observation 33',str(snapshots[0][1]))
        self.request()
        dreaming.due(self.worker,6)
        self.assertEqual(self.brain.hits,4)
        dreaming.due(self.worker,7)
        self.assertEqual(self.brain.hits,0)
        self.brain._expires = 0
        dreaming.due(self.worker,8)
        self.assertEqual(self.brain.hits,0)
        self.start()
        dreaming.due(self.worker,9)
        self.assertEqual(self.brain.hits,0)
        self.assertEqual(self.card(), snapshots[0])
        verify.verify(self.root)

    def test_late_correction_and_early_uncited_withdrawal(self):
        dreaming.due(self.worker,1)
        self.submit('corrected',1,replaces='a33')
        self.assertIsNone(self.card()[0])
        self.assertFalse(self.worker.step())
        self.assertEqual(len(self.brain._previous),2)
        self.queries.clear()
        dreaming.due(self.worker,2)
        self.assertEqual(self.brain.hits,2)
        self.assertNotIn('a observation 33',str(self.queries))
        self.assertIn('corrected observation',str(self.card()[1]))
        self.assertNotIn(34,self.card()[0]['inputs'])
        ms.withdraw(self.store,'a1')
        self.assertIsNone(self.card()[0])
        dreaming.due(self.worker,3)
        self.assertEqual(self.brain.hits,0)
        self.assertNotIn(2,self.card()[0]['inputs'])
        verify.verify(self.root)

    def test_multiple_subjects_never_mix(self):
        with self.store.connection() as db:
            spaces.identify(db,spaces.Identity(subject='ivy',label='Ivy',previous=0))
        self.submit('b',34,who='ivy')
        self.assertEqual(dreaming.due(self.worker,1),2)
        self.submit('new',1,who='ivy')
        self.assertEqual(dreaming.due(self.worker,2),1)
        self.assertEqual(self.brain.hits,6)
        self.assertNotIn('new observation',str(self.card()[1]))
        with self.store.connection() as db:
            self.assertIn('new observation',str(recall.card(db,'ivy','person')))
        verify.verify(self.root)

    def test_preflight_and_runtime_cap_fail_closed_without_retry_loop(self):
        for limit, expected in ((3,0),(4,4)):
            self.start(limit)
            self.queries.clear()
            with patch.object(self.brain,'score', wraps=self.brain.score) as score:
                with self.assertRaises(incremental.DreamBudgetExceeded):
                    dreaming.due(self.worker,1)
                if not expected:
                    score.assert_not_called()
            self.assertEqual(len(self.queries),expected)
            self.assertTrue(self.brain.blocked)
            self.assertFalse(self.brain._previous)
            self.assertEqual(dreaming.due(self.worker,20),0)
            self.assertEqual(len(self.queries),expected)
            self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'),[(0,)])
            self.assertIsNone(self.card()[0])
        self.assertEqual(self.rows('SELECT failure FROM dream_runs'),[('DreamBudgetExceeded',)]*2)

    def test_rollback_and_explicit_owner_recovery(self):
        dreaming.due(self.worker,1)
        old = self.card()
        self.submit('extra',1)
        with patch('observatory.compaction.compact', side_effect=RuntimeError('hidden detail')):
            with self.assertRaises(RuntimeError):
                dreaming.due(self.worker,2)
        # The failed dream rolls back the stored revision, not the accepted
        # receipt. The old card must remain hidden until a successful rebuild.
        self.assertTrue(old[1])
        self.assertEqual(self.card(),(old[0], {}))
        self.assertFalse(self.brain._previous)
        self.assertEqual(dreaming.due(self.worker,3),0)
        self.request()
        self.assertEqual(dreaming.due(self.worker,4),1)
        self.assertEqual(self.brain.hits,0)
        self.assertFalse(self.brain.blocked)
        self.assertIn('extra',str(self.card()[1]))
        verify.verify(self.root)

    def test_concurrent_withdrawal_stops_warm_dream(self):
        dreaming.due(self.worker,1)
        # Interrupt immediately after a verified warm hit.
        original = self.brain._leaf
        def interrupt(*args):
            result = original(*args)
            self.assertEqual(self.brain.hits,1)
            ms.withdraw(self.store,'a0')
            return result
        with patch.object(self.brain, '_leaf', side_effect=interrupt):
            with self.assertRaisesRegex(ValueError, 'Sources changed'):
                dreaming.due(self.worker,2)
        self.assertFalse(self.brain._previous)
        self.assertIsNone(self.card()[0])

    def test_pause_and_cancel(self):
        dreaming.due(self.worker,1)
        with self.store.connection() as db:
            db.execute("UPDATE runtime SET paused='maintenance'")
        self.assertFalse(self.worker.step())
        self.assertFalse(self.brain._previous)
        with self.store.connection() as db:
            db.execute('UPDATE runtime SET paused=NULL')
        self.request()
        def cancel(*args):
            with self.store.connection() as db:
                db.execute('UPDATE notebook SET dream_request=NULL')
            return self.reply(*args)
        self.brain.routes.callback = cancel
        with self.assertRaisesRegex(ValueError,'cancelled'):
            dreaming.due(self.worker,2)
        self.assertFalse(self.brain._previous)


    def test_default_owner_dream_reuses_and_rebuild_rescores_without_schedule(self):
        from observatory import notebook
        self.brain = models(self.profile, generate=self.reply)
        self.worker = learning.Worker(self.store, self.brain, self.model)
        self.assertEqual(self.brain.policy, incremental.Policy())
        self.assertEqual(dreaming.due(self.worker, 500), 0)
        for tick, (action, expected) in enumerate([('dream', 0), ('dream', 4), ('rebuild', 0), ('dream', 4)], 1):
            with self.store.connection() as db:
                notebook.change(db, notebook.Control(action=action, generation=notebook.controls(db)['generation']))
            with patch.object(self.brain, 'score', wraps=self.brain.score) as score:
                self.assertEqual(dreaming.due(self.worker, tick), int(tick == 1))
                self.assertEqual(score.call_count, 34 if tick in (1,3) else 0)
            self.assertEqual(self.brain.hits, expected)
            run = self.rows('SELECT trigger,reflection_calls,reused_batches,reused_pairs FROM dream_runs ORDER BY id DESC')[0]
            self.assertEqual(run, ('rebuild' if action == 'rebuild' else 'requested', self.brain.calls, expected, 0))
        self.assertEqual(self.rows('SELECT count(*) FROM experiences'), [(34,)])
        self.assertEqual(self.rows("SELECT count(*) FROM memories WHERE kind='card'"), [(1,)])
        verify.verify(self.root)


class Options(unittest.TestCase):
    def test_policy_limits(self):
        for args in [('x',True,1),('x',2,0),('',3,5),('x',31,5),('x',3,False)]:
            with self.assertRaises(ValueError):
                incremental.Policy(*args)
