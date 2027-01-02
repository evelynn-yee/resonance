"""Worker recovery and repair tests. All inputs, models and spaces are disposable."""
import io
import os
from pathlib import Path
import struct
from unittest.mock import patch

from observatory import dreaming, incremental, learning, memory_store as ms, memory_worker, model_routes, spaces
from observatory.verify import verify
from test_memory_first import Script, Setup


class WorkerCLI(Setup):
    def setUp(self):
        super().setUp()
        self.sid = spaces.registry(self.root)[0]['id']
        self.keys = Path(self.folder.name)/'keys'
        self.keys.mkdir(mode=0o700)
        for area in model_routes.AREAS:
            path = self.keys/('model-'+area)
            path.write_text('llama/fixture\ninvented-'+area+'\n')
            path.chmod(0o600)
        self.enterContext(patch.dict(os.environ, clear=True, OBSERVATORY_CONFIG=str(self.root.config),
                                     OBSERVATORY_DATA=str(self.root.data), OBSERVATORY_EMBED_REVISION='fixture'))
        self.enterContext(patch.object(memory_worker.signal, 'signal'))
        self.enterContext(patch('sys.stderr', new_callable=io.StringIO))
        self.enterContext(patch('sys.stdout', new_callable=io.StringIO))

    def invoke(self, action, *args, bound=True):
        flags = ['--model-keys', str(self.keys)] if bound else []
        with patch('sys.argv', ['worker', self.sid, action, *flags, *args]):
            memory_worker.main()

    def test_run_always_has_a_policy_without_requiring_a_schedule(self):
        for flags, expected, interval in [
                ([], incremental.Policy('notebook', 10, 512), None),
                (['--reflection-limit', '8'], incremental.Policy(max_calls=8), None),
                (['--full-every', '3'], incremental.Policy(refresh_every=3), None),
                (['--dream-revision', 'v2', '--dream-seconds', '70'], incremental.Policy(revision='v2'), 70)]:
            with self.subTest(flags=flags), patch.object(learning.Worker, 'run', autospec=True) as run:
                self.invoke('run', '--semantic-themes', *flags)
                worker, _ = run.call_args.args
                self.assertIsInstance(worker.models, incremental.Models)
                self.assertEqual(worker.models.policy, expected)
                self.assertEqual(worker.interval, interval)
                self.assertTrue(worker.semantic_themes)
                self.assertEqual(worker.embedder.revision, 'llama:fixture')

    def test_model_actions_require_bindings_and_valid_settings(self):
        for action in ('run', 'dream', 'drain', 'reindex'):
            with self.subTest(action=action), self.assertRaises(SystemExit):
                self.invoke(action, bound=False)
        for action, flags in [('run', ['--full-every', '1']), ('run', ['--dream-revision', '']),
                              ('run', ['--reflection-limit', '0']), ('run', ['--dream-seconds', '0']),
                              ('dream', ['--full-every', '3']), ('drain', ['--semantic-themes']),
                              ('inspect', []), ('run', ['--profile', 'file']), ('run', ['--gateway'])]:
            with self.subTest(action=action, flags=flags), self.assertRaises(SystemExit):
                self.invoke(action, *flags)
        (self.keys/'model-interpretation').write_text('openai/fixture\ninvented-key\n')
        with self.assertRaises(SystemExit):
            self.invoke('drain')
        with patch.object(learning.Worker, 'step', return_value=False) as step:
            self.invoke('drain', '--allow-openai')
            step.assert_called_once_with(flush=True)

    def test_one_shot_records_rebuild_even_without_a_schedule(self):
        with patch('httpx.Client.stream', side_effect=AssertionError('Unexpected provider request')) as client:
            self.invoke('dream')
            client.assert_not_called()
        self.assertEqual(self.rows('SELECT trigger,revised,reflection_calls FROM dream_runs'), [('rebuild', 0, 0)])

    def test_one_shot_dream_forces_rebuild_and_releases_lock_on_error(self):
        with patch.object(dreaming, 'consolidate', side_effect=TimeoutError) as consolidate:
            with self.assertRaises(TimeoutError):
                self.invoke('dream', '--reflection-limit', '7')
            worker, = consolidate.call_args.args
            self.assertEqual(worker.models.policy.max_calls, 7)
            self.assertEqual(consolidate.call_args.kwargs, {'rebuild': True})
        with learning.worker_lock(self.store):
            pass

    def test_running_worker_excludes_other_model_actions_in_this_space(self):
        with learning.worker_lock(self.store), patch.object(dreaming, 'consolidate') as dream, \
                patch.object(ms, 'reindex') as reindex, patch.object(learning.Worker, 'step', side_effect=AssertionError) as step:
            for action in ('run', 'dream', 'drain', 'reindex'):
                with self.subTest(action=action), self.assertRaises(BlockingIOError):
                    self.invoke(action)
            dream.assert_not_called()
            reindex.assert_not_called()
            step.assert_not_called()
            with learning.worker_lock(self.space('owl')):
                pass
            self.invoke('inspect', bound=False)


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
        return self.rows("SELECT id FROM memories WHERE kind='interpretation' AND state='current'")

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
        self.assertFalse(self.brain.trace)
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
                         [('interpretation',)])

    def test_correction_never_silently_skips_an_ordinary_observation(self):
        self.drain('paper','clay')
        self.assertTrue(self.put('new','skip this',replaces='clay'))
        self.drain()
        self.assertEqual(self.rows('SELECT experience FROM memory_content ORDER BY experience'),
                         [('paper',),('skip this',)])
        self.assertTrue(self.put('new','skip this',replaces='clay'))
        self.assertFalse(self.worker.step())

    def test_pause_during_interpretation_stops_before_scoring(self):
        def pause(*args):
            self.run_sql("UPDATE runtime SET paused='operator'")
            return 'A reading'

        with patch.object(self.brain, 'interpret', side_effect=pause):
            self.drain('paper')
        self.assertFalse(self.brain.trace)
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
        for stage, table in [('assess', 'experiences')]:
            for interrupt in [paused, failed]:
                with patch.object(self.brain, stage, side_effect=interrupt):
                    self.worker.step()
                self.assertFalse(self.worker.step())
                self.assertEqual(self.rows(f"SELECT attempts,reason FROM {table} WHERE state='pending'"), [(0, None)])
                self.assertEqual(len(self.current()),1)
                self.run_sql('UPDATE runtime SET paused=NULL')
            self.assertTrue(self.worker.step())
        self.assertEqual(len(self.current()), 2)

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
            ('''INSERT INTO memory_vectors SELECT 3,model,revision,dimensions,embedding
                FROM memory_vectors WHERE memory=1''', ()),
        ]:
            with self.subTest(stmt=stmt):
                self.run_sql(stmt, *args)
                with self.assertRaisesRegex(RuntimeError, 'reindex'):
                    verify(self.root)
                self.assertEqual(ms.reindex(self.store, self.model), 2)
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
            self.assertEqual(len(self.current()), 2)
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
