"""Invented derivatives only; no inference service or operational notebook."""
import json
import time
from unittest.mock import Mock, patch

from observatory import compaction, linked, search, spaces
from observatory import memory_store as ms
from test_linked import LinkedSetup
from test_unified_recall import seed_unified


class Search(LinkedSetup):
    def add(self, db, event, body, values=(1, 0), subject='fern', view='person', state='current'):
        db.execute("""INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,state)
                      VALUES(?,?,?,'synthetic','today','raw canary','fixture','kept')""", (event,subject,view))
        return ms.add(db, subject, view, 'interpretation', body, ms.Vector.make(self.model, values),
                      event=event, state=state)

    def test_index_rebuild_includes_only_live_readings_and_rolls_back(self):
        with self.store.connection() as db:
            key = self.add(db, 'live', 'Weather vane')
            self.add(db, 'held', 'Weather review', state='review')
            ms.retire(db, [self.add(db, 'gone', 'Weather retired')])
            ms.add(db, 'fern', 'person', 'card', json.dumps({'fields':{'interests':'Weather'}}),
                   ms.Vector.make(self.model, [1,0]), sources=[key])
            db.execute('DELETE FROM recall_entries')
            db.execute(search._ADD)
        with self.store.connection() as db:
            scopes = [('fern','person')]
            def matches():
                return set(search._lexical(db, scopes, {'weather','canary'}))
            self.assertEqual(matches(), {key})
            sig = db.execute('SELECT memory,b0 FROM recall_entries').fetchall()
            self.assertEqual([r[0] for r in sig], [key])
            self.assertIsNotNone(sig[0][1])
            ms.Vector.make(self.model, [0,1]).save(db,key)
            self.assertNotEqual(db.execute('SELECT b0 FROM recall_entries').fetchone()[0], sig[0][1])
            ms.retire(db,[key])
            self.assertFalse(matches())
            self.assertFalse(db.execute('SELECT 1 FROM recall_entries').fetchone())
            db.rollback()
            self.assertEqual(matches(), {key})
            self.assertEqual(db.execute('SELECT memory,b0 FROM recall_entries').fetchall(), sig)

    def test_large_hot_scope_uses_buckets_and_keeps_old_keyword_with_zero_cosine(self):
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='elm', label='Elm', previous=0))
            near = self.add(db, 'old', 'Folded birds')
            keyword = self.add(db, 'rare', 'Amber glass', (0,1))
            for i in range(search.EXACT + 10):
                self.add(db, f'd{i}', f'Other topic {i}', (0,1))
            for i in range(search.POSTINGS + 5):
                self.add(db, f'x{i}', f'Amber private {i}', subject='elm')
            vector = ms.Vector.make(self.model, [1,0])
            scopes = [('fern','person')]
            self.assertEqual(search._semantic(db, scopes, vector), {near})
            self.assertEqual(set(search._lexical(db, scopes, {'amber'})), {keyword})
            self.assertLessEqual(len(search._lexical(db, scopes, {'other'})), search.POSTINGS)
        self.reader.semantic = self.model
        with patch.object(ms, 'active', side_effect=AssertionError('unbounded read')), \
                patch.object(search, 'rerank', wraps=search.rerank) as rank:
            result = self.read('Amber origami?')
            self.assertEqual(rank.call_args.args[2], {near,keyword})
        self.assertEqual([m['value'] for m in result['memories']],
                         ['About the speaker: Amber glass', 'About the speaker: Folded birds'])
        self.assertNotIn('canary', json.dumps(result))

    def test_neighbour_bucket_is_a_candidate_not_a_score(self):
        # One flipped bit per band; neither candidate is in an exact bucket.
        # The second has the same signs but most mass points away from the cue.
        with self.store.connection() as db, patch.object(search, 'EXACT', 1):
            good = self.add(db, 'near', 'Folded birds', [-1]*8 + [1]*56)
            bad = self.add(db, 'far', 'False positive', [-20]*8 + [1]*56)
            vector = ms.Vector.make(self.model, [1]*64)
            scopes = [('fern','person')]
            self.assertEqual(search._semantic(db, scopes, vector), {good,bad})
            rows = search.ranked(db, scopes, {'origami'}, vector, time.monotonic()+1)
            self.assertEqual([r['id'] for r in rows], [good])

    def test_exact_small_scope_all_views_and_lexical_hit_survives_four_cosine_hits(self):
        with self.store.connection() as db:
            self.add(db, 'low', 'Amber glass', (0,1))
            self.add(db, 'other', 'Tin roof')
            self.add(db, 'more', 'Drifting clouds')
            self.add(db, 'self', 'Consider birds', subject='kite', view='self')
            self.add(db, 'bond', 'Share sketches', view='relationship')
        self.reader.semantic = self.model
        result = self.read('"Amber" OR (glass*) NOT canary')
        self.assertEqual([m['value'] for m in result['memories']], [
            'About the speaker: Amber glass', 'Your side of this relationship: Share sketches',
            'About yourself: Consider birds', 'About the speaker: Drifting clouds'])
        self.assertFalse(self.read('canary', sender=dict(self.web,external_id='unknown'))['memories'])

    def test_archive_requires_matching_live_representative_and_authorized_membership(self):
        with self.store.connection() as db:
            representative = self.add(db,'birds','Sketches of birds')
            a = self.add(db,'a','Blue swallow')
            b = self.add(db,'b','Red starling')
            other = self.add(db,'c','Blue private', view='relationship')
            db.executemany('INSERT INTO compact_members VALUES(?,?)', [(a,representative),(b,representative)])
            self.assertEqual(search._semantic(db, [('fern','person')], ms.Vector.make(self.model,[1,0])),
                             {representative})
        self.assertFalse(self.read('swallow')['memories'])
        self.assertEqual(self.read('birds: swallow details?')['memories'], [
            dict(kind='interpretation', value='About the speaker: Sketches of birds'),
            dict(kind='interpretation', value='About the speaker: Blue swallow')])
        with patch.object(compaction,'expand',return_value=[{'id':other}, {'id':a, 'body':'forged'}]):
            self.assertEqual([r['value'] for r in self.read('birds: swallow details?')['memories']],
                             ['About the speaker: Sketches of birds','About the speaker: Blue swallow'])
        self.reader.semantic = self.model
        self.assertNotIn('swallow', json.dumps(self.read('swallow')))
        self.reader.semantic = None
        ms.withdraw(self.store,'birds')
        self.assertFalse(self.read('birds')['memories'])
        self.assertEqual(self.read('swallow')['memories'][0]['value'], 'About the speaker: Blue swallow')

    def test_expired_or_interrupted_optional_work_keeps_complete_standing_cards(self):
        seed_unified(self.store, 'fern')
        baseline = self.read()['cards']
        self.reader.semantic = Mock()
        with patch.object(linked, 'OPTIONAL_SECONDS', -1):
            reply = self.read()
        self.reader.semantic.query.assert_not_called()
        self.assertEqual((reply['cards'],reply['memories'],reply['mentions']), (baseline,[],[]))
        self.reader.semantic = None
        with patch('observatory.recall.time') as clock:
            clock.monotonic.return_value = time.monotonic()
            def exhaust(db, *_):
                clock.monotonic.return_value += 5
                db.execute('''WITH RECURSIVE t(n) AS (VALUES(0) UNION ALL SELECT n+1 FROM t WHERE n<100000)
                              SELECT sum(n) FROM t''').fetchone()
                self.fail('Optional query was not interrupted')
            with patch.object(search, 'ranked', side_effect=exhaust):
                reply = self.read()
        self.assertEqual((reply['cards'],reply['memories'],reply['mentions']), (baseline,[],[]))

    def test_controls_rechecked_even_on_optional_timeout(self):
        seed_unified(self.store, 'fern')
        def disable(*_):
            with self.store.connection() as db:
                db.execute('UPDATE notebook SET recall=0')
            raise TimeoutError
        with patch.object(search, 'ranked', side_effect=disable):
            self.assertIsNone(self.read())
