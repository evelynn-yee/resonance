"""A cold restore must be complete and safe to reopen, not just numbered 22."""
import json
import sqlite3
from unittest.mock import patch

from observatory import dreaming, learning, maintenance, memory_store as ms, spaces
from observatory.verify import verify
from test_maintenance import Fixture, snapshot
from test_memory_first import DreamScript, Map


class ColdBackup(Fixture):
    def setUp(self):
        super().setUp()
        self.worker = learning.Worker(self.child, DreamScript(), Map())
        for event in ('first', 'second'):
            self.assertTrue(ms.enqueue(self.child, event=event, subject='fern', text='Folded ' + event,
                                       origin='user', scope='synthetic', authorized=True))
            self.assertTrue(self.worker.step())

    def test_history_and_support_survive_restore(self):
        self.assertEqual(dreaming.consolidate(self.worker), 1)
        sid = spaces.create(self.root, 'owl')['id']
        with spaces.lookup(self.root, sid).connection() as db:
            db.execute("UPDATE runtime SET paused='operator'")
            db.execute('UPDATE notebook SET recall=0')
        with self.child.connection() as db:
            db.execute("""INSERT INTO dream_runs(finished,trigger,revised,reflection_calls,reused_batches,reused_pairs)
                          VALUES('2027-01-01','rebuild',0,4,3,2)""")
        self.cli('backup')
        frozen = snapshot(self.backup)
        receipt = self.cli('restore')
        self.assertEqual(receipt, json.loads((self.base / 'restore/maintenance.json').read_text()))
        dst = self.store(self.base / 'restore')
        dst.start()
        spaces.recover(dst)
        verify(dst)
        child = spaces.lookup(dst, self.sid)
        with child.connection() as db:
            self.assertEqual(tuple(db.execute('''SELECT reflection_calls,reused_batches,reused_pairs FROM dream_runs
                                                 WHERE trigger='rebuild' ''').fetchone()), (4, 3, 2))
            self.assertEqual(db.execute('SELECT count(*) FROM supports').fetchone()[0], 2)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE memories SET body='change'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE notebook SET episodes=1')
        with spaces.lookup(dst, sid).connection() as db:
            self.assertEqual(tuple(db.execute('SELECT paused,recall FROM runtime,notebook').fetchone()), ('operator', 0))
            self.assertFalse(db.execute('SELECT * FROM memories').fetchall())
        ms.withdraw(child, 'first')
        verify(dst)
        with child.connection() as db:
            self.assertEqual(db.execute("SELECT state FROM memories WHERE kind='card'").fetchone()[0], 'retired')
        self.assertEqual(snapshot(self.backup), frozen)

    def test_reject_classic_or_incomplete_cards_even_when_retired(self):
        from observatory.fields import FOUNDATIONS
        body = dict(fields=dict.fromkeys(FOUNDATIONS['person']), citations={}, inputs=[1, 2], themes={}, journal=[])
        for change in (dict(inputs=[1]), dict(inputs=[1, 1, 2]), dict(fields={}),
                       dict(themes={'theme_01': 1}), dict(journal=None), 'classic'):
            with self.subTest(change=change):
                invalid = dict(fields=body['fields'], citations={}, inputs=[1, 2]) if change == 'classic' else body | change
                with self.child.connection() as db:
                    key = ms.add(db, 'fern', 'person', 'card', json.dumps(invalid), None, sources=[1, 2], state='retired')
                with self.assertRaisesRegex(RuntimeError, 'card lineage'):
                    verify(self.root)
                self.cli('backup', bad=True)
                with self.child.connection() as db:
                    db.execute('DELETE FROM supports WHERE derived=?', (key,))
                    db.execute('DELETE FROM memories WHERE id=?', (key,))

    def test_crossed_support_with_valid_foreign_keys(self):
        with self.child.connection() as db:
            db.execute('INSERT INTO supports VALUES(2,1)')
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
        self.cli('backup', bad=True)

    def test_late_failure_discards_all_staged_databases(self):
        self.cli('backup')
        before = snapshot(self.base)
        original = maintenance._reset_capture

        def fail_child(store):
            original(store)
            if store.data.name == self.sid:
                raise sqlite3.OperationalError('CANARY')

        with patch.object(maintenance, '_reset_capture', fail_child):
            self.cli('restore', bad=True)
        self.assertFalse((self.base / 'restore').exists())
        self.assertEqual(snapshot(self.base), before)
        self.assertFalse(list(self.base.glob('.observatory-*')))
        self.assertEqual(self.cli('restore')['schema'], 22)

    def test_same_version_with_legacy_tables_is_not_current(self):
        with self.child.connection() as db:
            db.execute('CREATE TABLE jobs(id TEXT PRIMARY KEY)')
        before = snapshot(self.source)
        for check in (self.child.start, lambda: spaces.recover(self.root),
                      lambda: spaces.require_current(self.root), lambda: verify(self.root)):
            with self.assertRaisesRegex(RuntimeError, 'fresh'):
                check()
        self.cli('backup', bad=True)
        self.assertEqual(snapshot(self.source), before)
