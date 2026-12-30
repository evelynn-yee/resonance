"""Worker recovery and repair tests. All inputs, models and spaces are disposable."""
import json
import struct
import unittest
from unittest.mock import patch

from observatory import learning, memory_inference, memory_models, memory_store as ms, memory_worker
from observatory.verify import verify
from test_memory_first import Script, Setup


class Gateway(unittest.TestCase):
    @patch.object(memory_worker.subprocess, 'run')
    def test_gateway_requires_exact_route_and_one_output(self, run):
        role = memory_inference.Interpreter(provider='openai', model='chosen')
        args = (memory_models.COMMON, {'memory': 'paper birds'}, memory_models.READING)
        response = dict(ok=True, provider='openai', model='chosen', transport='gateway',
                        authProfileIdHash='fixture', outputs=[dict(text='one reply')])
        run.return_value.stdout = json.dumps(response)
        self.assertEqual(memory_worker.gateway(role, *args), 'one reply')
        argv, = run.call_args.args
        self.assertEqual(argv[argv.index('--model') + 1], 'openai/chosen')
        self.assertIn('--prompt-stdin', argv)
        self.assertIn('paper birds', run.call_args.kwargs['input'])
        for change in [dict(ok=False), dict(provider='other'), dict(model='other'),
                       dict(transport='direct'), dict(authProfileIdHash=''), dict(outputs=[])]:
            run.return_value.stdout = json.dumps(response | change)
            with self.assertRaises(ValueError):
                memory_worker.gateway(role, *args)
        run.reset_mock()
        with self.assertRaises(ValueError):
            memory_worker.gateway(memory_inference.Interpreter(provider='llama', model='chosen'), *args)
        run.assert_not_called()


class Worker(Setup):
    def setUp(self):
        super().setUp()
        self.brain = Script()
        self.worker = learning.Worker(self.store, self.brain, self.model)

    def run_sql(self, sql, *args):
        with self.store.connection() as db:
            db.execute(sql, args)

    def drain(self, *events):
        for event in events:
            self.assertTrue(self.put(event, event))
        for _ in range(80):
            if not self.worker.step():
                return
        self.fail('Worker never reached idle')

    def current(self):
        return self.rows("SELECT id FROM memories WHERE kind='understanding' AND state='current'")

    def test_capture_generation_and_manual_pause(self):
        self.assertFalse(self.put('a', 'first', capture_generation=0))
        self.run_sql('UPDATE notebook SET capture=1,generation=1')
        for stale in (0, True, '1', 1.0):
            self.assertFalse(self.put('a', 'first', capture_generation=stale))
        self.assertTrue(self.put('a', 'first', capture_generation=1))
        self.run_sql("UPDATE runtime SET paused='maintenance'")
        self.assertTrue(self.put('a', 'first'))
        self.assertFalse(self.put('b', 'second', capture_generation=1))
        self.assertFalse(self.put('b', 'second', replaces='a'))
        self.assertFalse(self.worker.step())
        self.assertFalse(self.brain.calls)
        self.run_sql('UPDATE runtime SET paused=NULL')
        self.assertTrue(self.put('b', 'second', replaces='a', capacity=1))
        self.assertEqual(self.rows('SELECT event,state FROM experiences ORDER BY event'),
                         [('a', 'withdrawn'), ('b', 'pending')])

    def test_outage_exhausts_once_then_manual_retry_not_substantive_review(self):
        with patch.object(self.brain, 'assess', side_effect=TimeoutError('sensitive detail')) as score:
            self.drain('paper')
        self.assertEqual(score.call_count, 3)
        self.assertEqual(self.rows('SELECT state,attempts,reason,source FROM experiences'),
                         [('review', 3, 'TimeoutError', 'paper')])
        self.assertFalse(self.rows('SELECT * FROM memories'))
        self.assertEqual(ms.retry(self.store, 'paper'), 1)
        self.assertEqual(ms.retry(self.store, 'paper'), 0)
        self.drain('unsure', 'skip', 'conflict')
        for event in ('paper', 'unsure', 'skip', 'conflict', 'missing'):
            self.assertEqual(ms.retry(self.store, event), 0)
        self.assertEqual(self.rows("SELECT kind FROM memories WHERE state='review' ORDER BY id"),
                         [('interpretation',), ('understanding',)])

    def test_failed_screen_does_not_supersede_but_explicit_abstention_does(self):
        self.drain('paper', 'clay')
        before = self.current()
        self.assertEqual(len(before), 1)
        for failure in [TimeoutError('sensitive detail'), ValueError('bad JSON')]:
            with patch.object(self.brain, 'screen', side_effect=failure):
                self.drain('wood')
            self.assertEqual(self.current(), before)
            self.assertEqual(self.rows("SELECT attempts,reason FROM synthesis_jobs WHERE state='review'"),
                             [(3, type(failure).__name__)])
            self.assertEqual(ms.retry(self.store, 'wood'), 1)
            self.assertEqual(ms.retry(self.store, 'wood'), 0)
        with patch.object(self.brain, 'understand', return_value=None):
            self.drain()
        self.assertFalse(self.current())
        self.assertEqual(ms.retry(self.store, 'wood'), 0)

    def test_withdraw_does_not_reapprove_a_reviewed_cohort(self):
        self.drain('feather', 'conflict', 'silk', 'paper', 'stars')
        # A legitimate hold stays held even when its source is part of a later pattern.
        with patch.object(self.brain, 'screen', return_value='keep'):
            self.drain('clay')
        self.assertEqual(len(self.current()), 1)
        self.run_sql("UPDATE synthesis_jobs SET closed=1 WHERE state='review'")
        ms.withdraw(self.store, 'clay')
        self.assertFalse(self.current())
        self.assertEqual(self.rows("SELECT count(*) FROM synthesis_jobs WHERE state='pending'"), [(1,)])
        with patch.object(self.brain, 'understand', wraps=self.brain.understand) as combine:
            self.drain()
        # The exact remaining cohort already received a substantive review.
        combine.assert_not_called()
        self.assertFalse(self.rows("SELECT * FROM synthesis_jobs WHERE state='review' AND closed=0"))
        self.assertFalse(self.current())
        self.assertEqual(ms.retry(self.store, 'conflict'), 0)

    def test_rebuild_survivors_after_withdrawal_and_skipped_correction(self):
        self.drain('paper', 'clay', 'wood', 'silk', 'stars')
        ms.withdraw(self.store, 'wood')
        self.assertEqual(self.rows("SELECT proposal,screening FROM synthesis_jobs WHERE state='pending'"), [(None, None)]*3)
        with patch.object(self.brain, 'understand', wraps=self.brain.understand) as combine:
            self.drain()
        combine.assert_called_once()
        self.assertCountEqual(combine.call_args.args[0], ['Impression: '+x for x in ('paper','clay','silk')])
        self.assertTrue(self.put('new', 'skip this', replaces='clay'))
        self.assertFalse(self.current())
        self.drain()
        self.assertEqual(self.rows("SELECT state,source,reason FROM experiences WHERE event='new'"),
                         [('review', 'skip this', None)])
        self.assertEqual(ms.retry(self.store, 'new'), 0)
        self.assertEqual(self.rows("""SELECT i.event FROM supports JOIN memories u ON derived=u.id
            JOIN memories i ON source=i.id WHERE u.kind='understanding' AND u.state='current' ORDER BY i.event"""),
                         [('paper',), ('silk',)])
        self.assertTrue(self.put('new', 'skip this', replaces='clay'))
        self.assertFalse(self.worker.step())

    def test_withdrawing_the_pending_repair_focus_keeps_the_survivors_queued(self):
        self.drain('paper', 'clay', 'wood', 'silk')
        ms.withdraw(self.store, 'paper')
        ms.withdraw(self.store, 'silk')
        with patch.object(self.brain, 'understand', wraps=self.brain.understand) as combine:
            self.drain()
        combine.assert_called_once()
        self.assertCountEqual(combine.call_args.args[0], ['Impression: clay', 'Impression: wood'])
        self.assertEqual(len(self.current()), 1)

    def test_pause_during_interpretation_stops_before_scoring(self):
        def pause(*args):
            self.run_sql("UPDATE runtime SET paused='operator'")
            return 'A reading'

        with patch.object(self.brain, 'interpret', side_effect=pause):
            self.drain('paper')
        self.assertFalse(self.brain.calls)
        self.assertEqual(self.rows('SELECT state,attempts FROM experiences'), [('pending', 0)])

    def test_pause_during_success_and_failure_does_not_consume_work(self):
        def paused(*args):
            self.run_sql("UPDATE runtime SET paused='operator'")
            return 'keep'

        def failed(*args):
            paused()
            raise TimeoutError

        self.drain('paper')
        self.put('clay', 'clay')
        for stage, table in [('assess', 'experiences'), ('screen', 'synthesis_jobs')]:
            for interrupt in [paused, failed]:
                with patch.object(self.brain, stage, side_effect=interrupt):
                    self.worker.step()
                self.assertFalse(self.worker.step())
                self.assertEqual(self.rows(f"SELECT attempts,reason FROM {table} WHERE state='pending'"), [(0, None)])
                self.assertFalse(self.current())
                self.run_sql('UPDATE runtime SET paused=NULL')
            self.assertTrue(self.worker.step())
        self.assertEqual(len(self.current()), 1)

    def test_cold_verify_and_explicit_repair(self):
        self.drain('paper', 'clay', 'unsure')
        verify(self.root)
        evidence = self.rows('SELECT * FROM memories ORDER BY id')
        for stmt, args in [
            ('DELETE FROM memory_vectors WHERE memory=1', ()),
            ("UPDATE memory_vectors SET revision='different' WHERE memory=1", ()),
            ("UPDATE memory_vectors SET model='different' WHERE memory=1", ()),
            ('UPDATE memory_vectors SET dimensions=3,embedding=? WHERE memory=1', (struct.pack('3f',1,0,0),)),
            ('UPDATE memory_vectors SET embedding=? WHERE memory=1', (struct.pack('2f',float('nan'),0),)),
            ('UPDATE memory_vectors SET embedding=? WHERE memory=1', (struct.pack('2f',2,0),)),
            ('''INSERT INTO memory_vectors SELECT 4,model,revision,dimensions,embedding
                FROM memory_vectors WHERE memory=1''', ()),
        ]:
            with self.subTest(stmt=stmt):
                self.run_sql(stmt, *args)
                with self.assertRaisesRegex(RuntimeError, 'reindex'):
                    verify(self.root)
                self.assertEqual(ms.reindex(self.store, self.model), 3)
                verify(self.root)
                self.assertEqual(self.rows('SELECT * FROM memories ORDER BY id'), evidence)

    def test_model_change_requires_reindex_before_admitting_another_vector(self):
        self.drain('paper')
        with patch.dict('os.environ', OBSERVATORY_EMBED_REVISION='replacement-map'):
            self.drain('clay')
            self.assertEqual(self.rows('SELECT count(*) FROM memory_vectors'), [(1,)])
            self.assertEqual(ms.reindex(self.store, self.model), 1)
            self.assertEqual(ms.retry(self.store, 'clay'), 1)
            self.drain()
            self.assertEqual(len(self.current()), 1)
            verify(self.root)

    def test_repair_is_atomic_on_bad_batches_or_concurrent_changes(self):
        self.drain('paper', 'clay')
        before = self.rows('SELECT * FROM memory_vectors ORDER BY memory')
        for values in [[[0,1]], [[0,1],[1,0],[0,0,1]], [[0,1],[1,0],[0,0]]]:
            with patch.object(self.model, 'embed', return_value=values), self.assertRaises(ValueError):
                ms.reindex(self.store, self.model)
            self.assertEqual(self.rows('SELECT * FROM memory_vectors ORDER BY memory'), before)

        def revoke(texts):
            ms.withdraw(self.store, 'paper')
            return [[0,1]] * len(texts)

        with patch.object(self.model, 'embed', side_effect=revoke), self.assertRaisesRegex(ValueError, 'Changed'):
            ms.reindex(self.store, self.model)
        self.assertEqual(self.rows('SELECT * FROM memory_vectors'), [before[1]])
        verify(self.root)
