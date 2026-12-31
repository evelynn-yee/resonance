"""The predecessor must match its independent catalog hash, not just user_version."""
import json
import sqlite3
from unittest.mock import patch

from observatory import identities, memory_store as ms, migrations, spaces, storage
from observatory.verify import verify
from test_maintenance import BUILD, Fixture, snapshot

OLD = 'cb9b380bac61342dabddc033095c3ea315ba1da9686d5c4835ec2a5f3c80e147'


def prior_baseline():
    # The only DDL differences in cb9b380. Keep tests independent of Git and
    # fail closed via PREVIOUS_DDL if any shared definition changes.
    for sql in storage.BASELINE:
        if sql in migrations.FOUNDATION_SCHEMA:
            continue
        if sql.startswith(('CREATE TABLE exchanges ', 'CREATE INDEX exchange_thread ',
                           'CREATE INDEX episode_members ', 'CREATE TABLE episode_views ',
                           'CREATE INDEX views_by_episode ', 'CREATE TRIGGER immutable_exchange ')):
            continue
        yield sql.replace(",'grouped','abstained'", '').replace(
            '        episodes INTEGER NOT NULL DEFAULT 0 CHECK(episodes IN (0,1) AND episodes<=capture),\n', '')


def rows(store):
    with store.connection() as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")]
        tables = {name: [tuple(r) for r in db.execute(f'SELECT * FROM {name}')]
                  for name in names if name not in ('notebook', 'exchanges', 'episode_views', 'foundation_versions')}
        tables['receipt_ids'] = [tuple(r) for r in db.execute('SELECT rowid,event FROM experiences')]
        tables['notebook'] = tuple(db.execute('SELECT singleton,recall,dream_request FROM notebook').fetchone())
        return tables


class Upgrade(Fixture):
    build = OLD

    def setUp(self):
        with patch.object(storage, 'BASELINE', tuple(prior_baseline())), patch.object(storage, 'SCHEMA_VERSION', 20):
            super().setUp()
            self.second = spaces.create(self.root, 'owl')['id']
        for kind, subject in [('agent', 'kite'), ('human', 'fern')]:
            account = identities.Account(harness='openclaw', instance='stage', kind=kind, external_id=subject)
            identities.link(self.root, self.sid, identities.Link(account=account, subject=subject))
        with self.child.connection() as db:
            self.assertEqual(migrations._fingerprint(db), migrations.PREVIOUS_DDL)
            db.execute('UPDATE notebook SET capture=1,generation=42')
            db.execute('''INSERT INTO experiences(rowid,event,subject,perspective,scope,observed,source,
                          fingerprint,state) VALUES(7,'old','fern','person','synthetic','2026-01-01',NULL,
                          'withdrawn-marker','withdrawn')''')
            vec = ms.Vector('invented', 'revision-a', (1, 0))
            for key, event, state in [(12, 'new', 'kept'), (19, 'more', 'kept'), (23, 'hold', 'review'),
                                      (31, 'queued', 'pending')]:
                db.execute('''INSERT INTO experiences(rowid,event,subject,perspective,scope,observed,source,
                              fingerprint,state,replaces) VALUES(?,?,'fern','person','synthetic','2026-02-02',
                              'Paper birds',?,?,?)''', (key, event, 'proof-' + event, state,
                                                         'old' if event == 'new' else None))
                if state == 'kept':
                    ms.add(db, 'fern', 'person', 'interpretation', 'Folded ' + event, vec, event=event)
            card = ms.add(db, 'fern', 'person', 'card', '{"fields":{"interest":"origami"}}', vec, sources=[1,2])
            db.execute('INSERT INTO memory_pins VALUES(1)')
            db.execute("INSERT INTO relevance VALUES(2,'neighbours',1,1)")
            db.execute('INSERT INTO compact_members VALUES(2,1)')
            db.execute("INSERT INTO dream_runs VALUES(1,'2026-02-03','owner',1,NULL)")
            db.execute('INSERT INTO dream_cards VALUES(1,?)', (card,))
        with spaces.lookup(self.root, self.second).connection() as db:
            db.execute("UPDATE runtime SET paused='operator'")
            db.execute('UPDATE notebook SET recall=0')

    def test_migrate_and_cold_rollback(self):
        original = snapshot(self.source)
        self.assertEqual(self.cli('backup')['schema'], 20)
        frozen = snapshot(self.backup)
        self.assertEqual(self.cli('validate')['spaces'], 2)
        receipt = self.cli('upgrade')
        self.assertEqual((receipt['source_build'], receipt['build']), (OLD, BUILD))
        self.assertEqual(receipt['manifest_sha256'], frozen['manifest.json'])
        self.assertEqual(receipt, json.loads((self.base / 'upgrade/maintenance.json').read_text()))
        dst = self.store(self.base / 'upgrade')
        dst.start()
        spaces.require_current(dst)
        verify(dst)
        for sid in (None, self.sid, self.second):
            src = spaces.lookup(self.root, sid) if sid else self.root
            after = spaces.lookup(dst, sid) if sid else dst
            self.assertEqual(rows(src), rows(after))
            with after.connection() as db:
                self.assertEqual(migrations._fingerprint(db), migrations._current_ddl())
                self.assertFalse(db.execute('SELECT * FROM exchanges').fetchall())
                self.assertFalse(db.execute('SELECT * FROM episode_views').fetchall())
                policy = db.execute('SELECT capture,episodes,generation FROM notebook').fetchone()
                self.assertEqual(tuple(policy[:2]), (0, 0))
                self.assertNotEqual(policy[2], 42 if sid == self.sid else 0)
        child = spaces.lookup(dst, self.sid)
        with child.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE experiences SET source='overwrite' WHERE event='new'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE memories SET body='overwrite'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE notebook SET episodes=1')
            self.assertEqual(db.execute("SELECT count(*) FROM recall_terms WHERE recall_terms MATCH 'Folded'").fetchone()[0], 1)
        ms.withdraw(child, 'new')
        verify(dst)
        with child.connection() as db:
            self.assertFalse(db.execute('SELECT * FROM memory_pins').fetchall())
            self.assertFalse(db.execute('SELECT * FROM compact_members').fetchall())
            self.assertEqual(db.execute("SELECT state FROM memories WHERE kind='card'").fetchone()[0], 'retired')
        self.assertEqual(self.cli('restore')['schema'], 20)
        rollback = self.store(self.base / 'restore')
        restored = spaces.lookup(rollback, self.sid)
        self.assertEqual(rows(restored), rows(self.child))
        with restored.connection() as db:
            self.assertEqual(migrations._fingerprint(db), migrations.PREVIOUS_DDL)
            self.assertEqual(db.execute('SELECT capture FROM notebook').fetchone()[0], 0)
        self.assertEqual(snapshot(self.source), original)
        self.assertEqual(snapshot(self.backup), frozen)

    def test_late_failure_discards_all_staged_databases(self):
        self.cli('backup')
        before = snapshot(self.base)
        original = migrations._upgrade
        calls = []

        def fail_second(db):
            original(db)
            calls.append(True)
            if len(calls) == 2:
                raise sqlite3.OperationalError('CANARY')

        with patch.object(migrations, '_upgrade', fail_second):
            self.cli('upgrade', bad=True)
        self.assertEqual(len(calls), 2)
        self.assertFalse((self.base / 'upgrade').exists())
        self.assertEqual(snapshot(self.base), before)
        self.assertFalse(list(self.base.glob('.observatory-*')))
        self.assertEqual(self.cli('upgrade')['schema'], 22)

    def test_reserved_namespace_blocks_upgrade_not_rollback(self):
        with self.child.connection() as db:
            db.execute('''INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,state)
                          VALUES('episode:legacy','fern','person','synthetic','2026-03-01','bird','proof','pending')''')
        self.cli('backup')
        self.cli('upgrade', bad=True)
        self.assertFalse((self.base / 'upgrade').exists())
        self.assertEqual(self.cli('restore')['schema'], 20)

    def test_crossed_card_support_with_intact_foreign_keys(self):
        with self.child.connection() as db:
            db.execute('INSERT INTO supports VALUES(2,1)')
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
        self.cli('backup', bad=True)

    def test_invalid_link_and_spoofed_version(self):
        with self.root.connection() as db:
            db.execute("UPDATE external_links SET subject='missing' WHERE is_self=0")
        self.cli('backup', bad=True)
        with self.root.connection() as db:
            db.execute("UPDATE external_links SET subject='fern' WHERE is_self=0")
            db.execute('PRAGMA user_version=21')
        self.cli('backup', bad=True)


class Upgrade21(Fixture):
    build = 'd6002b4dd25015eb92964a042559abe297471f715abf8b90474a1ba606856461'

    def setUp(self):
        old = tuple(sql for sql in storage.BASELINE if sql not in migrations.FOUNDATION_SCHEMA)
        with patch.object(storage, 'BASELINE', old), patch.object(storage, 'SCHEMA_VERSION', 21):
            super().setUp()
        with self.child.connection() as db:
            self.assertEqual(migrations._fingerprint(db), migrations.SCHEMA_21_DDL)
            db.execute('UPDATE notebook SET capture=1,episodes=1')

    def test_install_empty_foundations_on_copy_only(self):
        original = snapshot(self.source)
        self.assertEqual(self.cli('backup')['schema'], 21)
        self.assertEqual(self.cli('upgrade')['schema'], 22)
        dst = self.store(self.base / 'upgrade')
        verify(dst)
        with spaces.lookup(dst, self.sid).connection() as db:
            self.assertFalse(db.execute('SELECT * FROM foundation_versions').fetchall())
            self.assertEqual(tuple(db.execute('SELECT capture,episodes FROM notebook').fetchone()), (0,0))
            self.assertEqual(spaces.agent_id(db), 'kite')
        self.assertEqual(original, snapshot(self.source))
