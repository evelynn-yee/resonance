import json
import os
import unittest
from unittest.mock import patch

import feedback_replay
import test_linked
from observatory import card_models, library, reconsider, understanding
from observatory.processor import Reject


class Blind(unittest.TestCase):
    report = test_linked.Linked.report

    def setUp(self):
        test_linked.Linked.setUp(self)
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN='http://fixture.invalid'))
        role = card_models.Role(provider='llama',model='paper')
        with self.store.connection() as db:
            card_models.configure(db,card_models.Configure(revision=card_models.settings(db)['revision'],
                                  roles=card_models.Pair(router=role,interpreter=role)))
            self.revision = card_models.settings(db)['revision']
        self.report('I like tea in winter.', field='context', stimulus='prompted')
        self.report('I like ice in summer.', field='context')
        self.entry = feedback_replay.seed_prior(self, 'Only ever drinks tea.')
        self.fresh = json.dumps(dict(reading='Seasonal preferences.', citations=[1,2]))
        self.verdict = json.dumps(dict(verdict='different', reason='A winter preference is conditional.'))

    def inspect(self):
        with self.store.connection() as db:
            data = understanding.attach(db,library.snapshot(db))
            return reconsider.reviews(db,data)

    def check(self):
        return reconsider.run(self.store,self.key,self.entry['prior'],reconsider.Request(
            revision=self.revision, snapshot=self.entry['snapshot']))

    def test_independent_read_then_comparison_never_evidence(self):
        self.report('I have coffee too.', field='context', review=True)
        with self.assertRaises(Reject):
            self.check()
        self.entry, = self.inspect()
        self.assertEqual(self.entry['reason'],'changed')
        with patch.object(card_models,'generate',side_effect=[self.fresh,self.verdict]) as gen:
            self.assertEqual(self.check()['verdict'],'different')
        first,second = gen.call_args_list
        self.assertNotIn('Only ever',str(first))
        self.assertIn('coffee',str(first))
        self.assertIn('prompted',str(first))
        self.assertIn('Only ever',str(second))
        self.assertNotIn('coffee',str(second))
        self.report('Unrelated hobby', field='interests')
        self.assertEqual(self.inspect()[0]['comparison']['verdict'],'different')
        with self.assertRaises(Reject):
            self.check()
        with self.store.connection() as db:
            self.assertEqual(len(library.sources(db)),4)
            self.assertEqual(db.execute('SELECT count(*) FROM changes').fetchone()[0],3)
            reconsider.resolve(db,self.key,self.entry['prior'],reconsider.Resolve(snapshot=self.entry['snapshot'],action='retire'))
        self.assertFalse(self.inspect())

    def test_race_and_invalid_citations(self):
        with patch.object(card_models,'generate',return_value=json.dumps(dict(reading='bad',citations=[9]))):
            with self.assertRaises(Reject):
                self.check()
        self.assertIsNone(self.inspect()[0]['comparison'])
        def withdraw(*args):
            with self.store.connection() as db:
                db.execute('DELETE FROM card_sources')
            return self.fresh
        with patch.object(card_models,'generate',side_effect=withdraw) as gen:
            with self.assertRaises(Reject):
                self.check()
            self.assertEqual(gen.call_count,1)
        self.assertFalse(self.inspect())

    def test_eight_conditions(self):
        for key,packet in feedback_replay.deck.packets():
            with self.subTest(case=key):
                cases = feedback_replay.replay(key,packet)
                self.assertEqual(len(cases),18)

    def test_consistent_reading_stays_review_only(self):
        agree = json.dumps(dict(verdict='consistent',reason='No change.'))
        with patch.object(card_models,'generate',side_effect=[self.fresh,agree]):
            self.assertEqual(self.check()['verdict'],'consistent')
        current, = self.inspect()
        self.assertEqual(current['comparison']['verdict'],'consistent')
        with self.store.connection() as db:
            reconsider.resolve(db,self.key,self.entry['prior'],reconsider.Resolve(snapshot=current['snapshot'],action='keep'))
            self.assertEqual(db.execute('SELECT state FROM understandings').fetchone()[0],'approved')
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],2)
        self.assertFalse(self.inspect())
