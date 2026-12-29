import os
import threading
import time
import unittest
from unittest.mock import patch

import test_linked
from observatory import cards, interpretation_index as index, library, linked, llama, semantic
from observatory import storage, understanding as u, verify


class Index(unittest.TestCase):
    text = 'They may enjoy making printed art by hand.'

    def setUp(self):
        e = self.e = test_linked.Linked()
        e.setUp()
        self.addCleanup(e.doCleanups)
        self.store = e.store
        self.model = semantic.Semantic(llama.Profile(url='http://localhost', model='demo'), 60)
        self.addCleanup(self.model.client.close)
        self.sent = []

        def embed(texts):
            self.sent.append(texts)
            return [(1., 0.) for _ in texts]

        self.model.embed = embed
        e.reader = linked.LinkedReader(e.root, 'stage', 'a' * 64, self.model, interpretations=True)
        self.job = e.report('Woodcuts', field='interests')['job']
        second = e.report('Bookbinding', field='interests')
        if second['state'] == 'pending':
            with self.store.connection() as db:
                version = db.execute('SELECT max(id) FROM changes WHERE card=?', (e.key,)).fetchone()[0]
                library.edit(db, e.key, library.Edit(field='interests', value='Bookbinding',
                             proposal=second['id'], previous=version))
        with self.store.connection() as db:
            _, info, _, _ = u.scope(db, e.key, 'interests')
        draft = u.Draft(decision='suggest', hypothesis=self.text, reason='Two crafts.', citations=[1, 2])
        with patch.object(u, 'suggest', return_value=draft):
            self.uid = u.run(self.store, e.key, u.Request(field='interests', context=info['context'], revision=None))['id']

    def review(self, action='approve'):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            u.review(db, self.e.key, self.uid, u.Review(action=action))

    def count(self):
        with self.store.connection() as db:
            return db.execute('SELECT count(*) FROM interpretation_vectors').fetchone()[0]

    def build(self):
        self.review()
        self.assertEqual(index.rebuild(self.store, self.model), 1)
        self.assertEqual(self.sent, [[self.text]])

    def test_only_interpretations_persist(self):
        self.assertEqual(index.rebuild(self.store, self.model), 0)
        self.assertFalse(self.e.facts('Woodcuts'))
        self.assertFalse(self.sent)
        self.build()
        storage.Store(self.store.config, self.store.data).start()
        verify.verify(self.e.root)
        with self.store.connection() as db:
            self.assertEqual(tuple(db.execute('SELECT interpretation, dimensions, length(embedding) FROM interpretation_vectors').fetchone()), (self.uid, 2, 8))
        self.assertFalse(self.e.facts('books', sender=dict(self.e.web, external_id='other')))
        self.assertFalse(self.e.facts('@Finch books'))
        expected = [dict(kind='person', field='interests', value=self.text, basis='interpretation')]
        self.assertEqual(self.e.facts('crafts'), expected)
        self.assertEqual(self.sent, [[self.text], ['crafts']])
        with patch.dict(os.environ, OBSERVATORY_EMBED_REVISION='changed'):
            self.assertFalse(self.e.facts('crafts'))
            self.assertEqual(self.e.facts('printed'), expected)
        self.review('retire')
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.e.facts('printed'))

    def test_withdraw_during_query(self):
        self.build()
        def withdraw(texts):
            cards.withdraw(self.store, cards.Perspective(observer='kite', subject='fern'), self.job)
            return [(1., 0.)]
        self.model.embed = withdraw
        self.assertFalse(self.e.facts('printed'))
        self.assertEqual(self.count(), 0)

    def test_rebuild_race_and_edit(self):
        self.build()
        def edit(texts):
            with self.store.connection() as db:
                row = db.execute('SELECT fact,max(id) FROM changes WHERE card=?', (self.e.key,)).fetchone()
                library.edit(db, self.e.key, library.Edit(field='interests', fact=row[0], previous=row[1], value='Cycling'))
            return [(1., 0.)]
        self.model.embed = edit
        with self.assertRaises(ValueError):
            index.rebuild(self.store, self.model)
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.e.facts('printed Cycling'))

    def test_unresolved_challenge_blocks_both_paths(self):
        self.build()
        with self.store.connection() as db:
            db.execute('''INSERT INTO reconsiderations(prior,snapshot,created,model,reading,citations,verdict,reason)
                          VALUES(?, 's','today','demo','other','[]','different','review')''', (self.uid,))
        self.assertFalse(self.e.facts('printed'))
        self.assertEqual(self.sent, [[self.text]])
        self.assertEqual(index.rebuild(self.store, self.model), 0)

    def test_timeout_never_returns_facts(self):
        self.build()
        release = threading.Event()
        self.model.embed = lambda texts: release.wait(2) or []
        try:
            start = time.monotonic()
            self.assertFalse(self.e.facts('Woodcuts'))
            self.assertLess(time.monotonic() - start, .25)
            self.assertEqual(self.e.facts('printed')[0]['basis'], 'interpretation')
            self.e.reader.semantic = None
            self.assertFalse(self.e.facts('Bookbinding'))
        finally:
            release.set()


class Upgrade(unittest.TestCase):
    def test_schema14_does_not_backfill(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            store = storage.Store(Path(folder)/'cfg', Path(folder)/'data')
            with patch.object(storage, 'MIGRATIONS', storage.MIGRATIONS[:14]):
                store.start()
                token = store.run_check()
            store.start()
            self.assertEqual(store.status()['schema_version'], 16)
            with store.connection() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM interpretation_vectors').fetchone()[0], 0)
                self.assertTrue(db.execute('SELECT 1 FROM checks WHERE token=?', (token,)).fetchone())
