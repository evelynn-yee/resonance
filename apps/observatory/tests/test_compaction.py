"""Invented observations and scripted dream decisions, no inference service."""
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from observatory import compaction as cp, dreaming, learning, memory_store as ms, retention, spaces
from test_memory_first import DreamScript, Setup


class Archive(Setup):
    def setUp(self):
        super().setUp()
        self.db = self.enterContext(self.store.connection())
        self.db.execute('BEGIN IMMEDIATE')

    def configure(self, **options):
        cp.configure(self.db, **(dict(enabled=True, trigger=3, target=1, days=0) | options))

    def add(self, body, *, near=None, redundant=True, score=20, vector=(1, 0), subject='fern',
            view='person', age=90, replaces=None):
        event = 'event-' + body
        observed = (datetime.now(UTC) - timedelta(days=age)).isoformat()
        self.db.execute("""INSERT INTO experiences(event,subject,perspective,scope,observed,source,
            fingerprint,state,replaces) VALUES(?,?,?,'synthetic',?,'raw canary','fixture','kept',?)""",
            (event, subject, view, observed, replaces))
        key = ms.add(self.db, subject, view, 'interpretation', body,
                     ms.Vector.make(self.model, vector), event=event)
        self.db.execute('UPDATE memories SET salience=? WHERE id=?', (score, key))
        self.db.execute('INSERT INTO relevance(memory,fingerprint,redundant,representative) VALUES(?,?,?,?)',
                        (key, 'fixture', redundant, near))
        return key

    def seed(self):
        root = self.add('Carved a bird', score=70, redundant=False)
        return root, [self.add('Carved a ' + wood + ' bird', near=root) for wood in ('cedar','pine','birch')]

    def visible(self):
        cp.verify(self.db)
        return {r[0] for r in self.db.execute('SELECT memory FROM recall_entries')}

    def test_limits_opt_in_and_age(self):
        root, members = self.seed()
        for options in ({}, dict(days=100), dict(enabled=False), dict(trigger=4)):
            if options:
                self.configure(**options)
            self.assertEqual(cp.compact(self.db), 0)
            self.assertEqual(self.visible(), {root, *members})
        for change in (dict(trigger=1), dict(target=3), dict(days=True), dict(enabled=1),
                       dict(days=-1), dict(days=3651), dict(trigger=1000001)):
            with self.assertRaises(ValueError):
                self.configure(**change)
        self.configure(days=30)
        self.assertEqual(cp.compact(self.db), 3)
        self.assertEqual(self.visible(), {root})

    def test_only_the_recall_set_changes_and_details_need_a_cue(self):
        root, members = self.seed()
        db = self.db
        card = ms.add(db, 'fern', 'person', 'card', '{"fields":{}}',
                      ms.Vector.make(self.model, [1,0]), sources=[root, *members])
        self.configure()
        self.assertEqual(cp.compact(db), 3)
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(cp.settings(db), dict(enabled=True, trigger=3, target=1, days=0,
                                              archived=3, representatives=1, pinned=0))
        self.assertEqual(self.visible(), {root})
        self.assertEqual(cp.expand(db, root, 'Which cedar details?'), [dict(
            id=members[0], kind='interpretation', body='Carved a cedar bird', view='person')])
        self.assertEqual(len(cp.expand(db, root, 'bird')), 2)
        for cue in ('tell more details', 'canary', 'unrelated'):
            self.assertEqual(cp.expand(db, root, cue), [])
        self.assertFalse(cp.expand(db, members[0], 'bird'))
        self.assertEqual(cp.restore(db), 3)
        self.assertFalse(cp.settings(db)['enabled'])
        self.assertEqual(self.visible(), {root, *members})
        self.assertFalse(cp.expand(db, root, 'bird'))
        self.assertEqual({r[0] for r in db.execute('SELECT memory FROM memory_vectors')},
                         {root, card, *members})
        self.assertEqual({r[0] for r in db.execute('SELECT source FROM supports WHERE derived=?', (card,))},
                         {root, *members})
        self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())

    def test_similarity_alone_cannot_hide_an_exception_or_cross_scopes(self):
        db = self.db
        spaces.identify(db, spaces.Identity(subject='elm', label='Elm', previous=0))
        root = self.add('Carves on weekends', score=90, redundant=False)
        self.add('Except during winter', near=root, redundant=False)
        self.add('No more carving', near=root, replaces='event-Carves on weekends')
        self.add('Important', near=root, score=80)
        self.add('Only neighbour is weak', near=root, vector=(.6,.8))
        self.add('Other person', near=root, subject='elm')
        self.add('Shared project', near=root, view='relationship')
        self.add('Singleton')
        self.add('New', near=root, age=1)
        unknown = self.add('Unassessed', near=root)
        db.execute('DELETE FROM relevance WHERE memory=?', (unknown,))
        self.configure(days=30)
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(len(self.visible()), 10)
        # Positive control: a strong direct match need not share words.
        self.add('Saturday whittling', near=root, vector=(.96,.28))
        self.assertEqual(cp.compact(db), 1)
        self.assertEqual(len(self.visible()), 10)

    def test_mutual_neighbours_and_chains_never_hide_a_representative(self):
        db = self.db
        a = self.add('First')
        b = self.add('Second', near=a)
        db.execute('UPDATE relevance SET representative=? WHERE memory=?', (b, a))
        c = self.add('Third', near=a)
        d = self.add('Fourth', near=b)
        self.configure()
        self.assertEqual(cp.compact(db), 2)
        self.assertEqual(self.visible(), {b, c})
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(self.visible(), {b, c})
        self.assertEqual({tuple(r) for r in db.execute('SELECT * FROM compact_members')}, {(a,b), (d,b)})

    def test_pin_reopens_one_member_and_disable_is_not_restore(self):
        root, members = self.seed()
        db = self.db
        cp.pin(db, members[0], True)
        self.configure()
        self.assertEqual(cp.compact(db), 2)
        self.assertEqual(self.visible(), {root, members[0]})
        cp.pin(db, members[0], False)
        self.assertEqual(cp.compact(db), 1)
        cp.pin(db, members[1], True)
        self.configure(enabled=False)
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(self.visible(), {root, members[1]})
        self.assertEqual(cp.settings(db)['pinned'], 1)
        self.assertEqual(cp.restore(db), 2)
        self.assertEqual(self.visible(), {root, *members})
        for key, value in [(True, True), (root, 1), (0, False)]:
            with self.assertRaises(ValueError):
                cp.pin(db, key, value)

    def test_refresh_existing_links_even_below_target_or_disabled(self):
        root, (a, b, c) = self.seed()
        db = self.db
        self.configure()
        self.assertEqual(cp.compact(db), 3)
        db.execute('UPDATE relevance SET redundant=0 WHERE memory=?', (a,))
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(self.visible(), {root, a})
        self.configure(enabled=False)
        db.execute('UPDATE memories SET salience=100 WHERE id=?', (b,))
        ms.Vector.make(self.model, [0,1]).save(db, c)
        self.assertEqual(cp.compact(db), 0)
        self.assertEqual(self.visible(), {root, a, b, c})

    def test_retire_member_then_representative(self):
        root, (a, b, c) = self.seed()
        db = self.db
        self.configure()
        cp.compact(db)
        ms.retire(db, [a])
        self.assertFalse(cp.expand(db, root, 'cedar'))
        self.assertEqual(cp.settings(db)['archived'], 2)
        self.assertEqual(self.visible(), {root})
        ms.retire(db, [root])
        self.assertFalse(cp.expand(db, root, 'bird'))
        self.assertEqual(self.visible(), {b, c})
        self.assertEqual(cp.restore(db), 0)
        with self.assertRaises(ValueError):
            cp.pin(db, root, True)

    def test_bounded_pass_resumes_below_trigger_and_stops_at_target(self):
        root, members = self.seed()
        db = self.db
        self.configure(target=2)
        with patch.object(cp, 'MAX_ARCHIVED', 1):
            for reducing in (1, 0):
                self.assertEqual(cp.compact(db), 1)
                self.assertEqual(db.execute('SELECT reducing FROM lifecycle').fetchone()[0], reducing)
        self.assertEqual(self.visible(), {root, members[-1]})
        self.assertEqual(cp.compact(db), 0)
        self.add('Another bird', near=root)
        self.assertEqual(cp.compact(db), 0)
        self.add('One more bird', near=root)
        self.assertEqual(cp.compact(db), 2)
        self.assertEqual(len(self.visible()), 2)

    def test_rollback_and_read_only_verification(self):
        root, members = self.seed()
        db = self.db
        self.configure()
        db.commit()
        db.execute('BEGIN IMMEDIATE')
        self.assertEqual(cp.compact(db), 3)
        db.rollback()
        self.assertEqual(self.visible(), {root, *members})
        cp.compact(db)
        db.execute('PRAGMA query_only=ON')
        cp.verify(db)
        db.execute('PRAGMA query_only=OFF')
        db.execute('INSERT INTO compact_members VALUES(?,?)', (root, members[0]))
        self.assertFalse(cp.expand(db, root, 'bird'))
        with self.assertRaises(ValueError):
            cp.verify(db)
        db.rollback()
        db.execute('DELETE FROM recall_entries')
        with self.assertRaises(ValueError):
            cp.verify(db)


class Replay(Setup):
    """Same evidence in two spaces. Script only model decisions and embeddings."""
    def replay(self, enabled):
        store = self.space('dawn' if enabled else 'dusk')
        with store.connection() as db:
            cp.configure(db, enabled=enabled, trigger=8, target=3, days=0)
            observer = ms.steward(db)
        brain = DreamScript()
        worker = learning.Worker(store, brain, self.model, dream_interval=86400)
        # Deliberate collision: all embeddings are identical, even the exception.
        # The final item wins nearest-neighbour ties for each earlier item.
        def score(target, neighbours, *, checkpoint):
            checkpoint()
            self.assertEqual(len(neighbours), 3)
            return (20, True) if 'copy' in target['value'] else (50, False)
        brain.score = score
        texts = ('Except on Fridays', 'Paper birds copy one', 'Paper birds copy two', 'Paper birds')
        for view in ('person', 'relationship', 'self'):
            for i, text in enumerate(texts):
                self.assertTrue(ms.enqueue(store, event=f'{view}-{i}', subject=observer if view=='self' else 'fern',
                    perspective=view, origin='user' if view=='person' else 'self', scope='synthetic',
                    authorized=True, text=text))
        for _ in range(20):
            if not worker.step():
                break
        else:
            self.fail('Queue did not drain')
        self.assertEqual(dreaming.due(worker, 86400), 3)
        # Re-reflection sees even archived inputs. No changed card, no new revision.
        self.assertEqual(dreaming.due(worker, 172800), 0)
        with store.connection() as db:
            cp.verify(db)
            ms.verify_vectors(db)
            cards = {view:json.loads(body) for view, body in db.execute(
                "SELECT perspective,body FROM memories WHERE kind='card' AND state='current'")}
            self.assertEqual(len(cards), 3)
            self.assertTrue(all(len(card['inputs']) == 4 for card in cards.values()))
            visible = db.execute('SELECT count(*) FROM recall_entries').fetchone()[0]
            self.assertEqual(cp.settings(db)['representatives'], 3 if enabled else 0)
            self.assertEqual(db.execute("""SELECT count(*) FROM recall_entries JOIN memories ON id=memory
                WHERE body LIKE '%except%'""").fetchone()[0], 3)
        if enabled:
            with patch.object(retention, 'REFRESH_EVERY', 1), patch.object(brain, 'score', return_value=(20, False)):
                self.assertEqual(dreaming.due(worker, 259200), 0)
            with store.connection() as db:
                self.assertEqual(cp.settings(db)['archived'], 0)
                cp.verify(db)
        return cards, visible

    def test_same_cards_smaller_index_and_refresh_without_card_revision(self):
        baseline, full = self.replay(False)
        compact, small = self.replay(True)
        self.assertEqual(compact, baseline)
        self.assertEqual((full, small), (12, 6))
