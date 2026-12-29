"""Cross-channel recall and formation with an invented installation."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from observatory import identities, interpret, library, linked, spaces, storage
from observatory.processor import Reject


class Linked(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = storage.Store(Path(tmp.name)/'cfg', Path(tmp.name)/'db')
        self.root.start()
        self.reader = linked.LinkedReader(self.root, 'stage', 'a' * 64)
        self.web = dict(harness='openclaw', instance='stage', kind='human', external_id='profile')
        self.chat = dict(self.web, harness='discord', external_id='111111111111111111')
        self.observer = dict(self.web, kind='agent', external_id='writer')
        self.sid = spaces.create(self.root, 'kite')['id']
        self.store = spaces.lookup(self.root, self.sid)
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='fern', label='Finch', previous=0))
            self.key = db.execute("SELECT id FROM library WHERE kind='person'").fetchone()[0]
        for account, subject in ((self.web,'fern'), (self.chat,'fern'), (self.observer,'kite')):
            identities.link(self.root, self.sid, identities.Link(account=account, subject=subject))

    def facts(self, cue='paper', **change):
        query = dict(observer=self.observer, sender=self.web, cue=cue)
        return self.reader.project(query | change)['facts']

    def report(self, text='paper maps', **change):
        data = dict(scope='personal', text=text, experienced='2004-04-02', field='preferences')
        return spaces.remember(self.store, self.key, spaces.Memory(**(data | change)))

    def test_projection_correction_and_unlink(self):
        r = self.report()
        self.assertEqual(r['state'], 'accepted')
        self.assertEqual(self.facts()[0]['value'], 'paper maps')
        self.assertEqual(self.facts(), self.facts(sender=self.chat))
        self.assertFalse(self.facts('database'))
        self.assertFalse(self.facts(sender=dict(self.web, external_id='Finch')))
        self.assertFalse(self.facts(observer=dict(self.observer, external_id='other')))
        with self.store.connection() as db:
            f = db.execute('SELECT id,fact FROM changes').fetchone()
            library.edit(db, self.key, library.Edit(fact=f['fact'], field='preferences', previous=f['id'], value='paper birds'))
        self.assertEqual(self.facts(sender=self.chat)[0]['value'], 'paper birds')
        self.assertEqual(self.facts(sender=self.chat)[0]['basis'], 'correction')
        link = next(x for x in identities.listing(self.root, self.sid) if x['account'] == self.chat)
        identities.unlink(self.root, self.sid, identities.Unlink(subject='fern', id=link['id']))
        self.assertFalse(self.facts(sender=self.chat))
        self.assertTrue(self.facts())

    def test_explicit_unique_mention_and_topic_required(self):
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='ink', label='Pip', previous=0))
            self.key = db.execute("SELECT id FROM library WHERE subject='ink' AND kind='person'").fetchone()[0]
        self.report('paper planes')
        self.assertFalse(self.facts('Pip likes paper?'))
        self.assertFalse(self.facts('@Pip likes film?'))
        self.assertEqual(self.facts('@Pip likes paper?')[0]['mention'], 'Pip')
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='ochre', label='Pip', previous=0))
        self.assertFalse(self.facts('@Pip likes paper?'))

    def test_no_perpetual_interaction_rule(self):
        with self.store.connection() as db:
            self.key = db.execute("SELECT id FROM library WHERE kind='relationship'").fetchone()[0]
        self.report('Use quiet voices for theater rehearsals', field='interaction')
        self.assertFalse(self.facts('Which database should we choose?'))
        self.assertEqual(self.facts('Any theater notes?')[0]['kind'], 'relationship')

    def test_conflict_and_tentative(self):
        self.report()
        self.assertEqual(self.report('paper planes')['state'], 'pending')
        self.assertEqual(self.report('paper flowers', review=True, field='context')['state'], 'pending')
        with self.store.connection() as db:
            grant = library.snapshot(db)['sources'][0]['grant_id']
        proposal = interpret.Proposal(field='interests', basis='inferred', value='paper sculpture', reason='possible interest')
        with patch.object(interpret, 'scripted', return_value=proposal):
            run = interpret.run(self.store, self.key, interpret.Run(grant=grant, revision=None, automatic=True))
        self.assertEqual(run['state'], 'accepted')
        with self.store.connection() as db:
            card = next(c for c in library.snapshot(db)['cards'] if c['id'] == self.key)
            self.assertTrue(card['timeline']['interests']['current'][0]['tentative'])
        self.assertEqual([f['value'] for f in self.facts()], ['paper maps'])

    def test_scored_retention_and_replay(self):
        def submit(event, veto=False, **ratings):
            score = dict(E=0, R=0, P=0, D=0, N=0, V=0, F=0, challenge=False, seed=False, uncertain=False, why='example')
            return spaces.remember(self.store, self.key, spaces.Observation(event_id=event, source_kind='user', score=score | ratings,
                text='paper maps', scope='synthetic', experienced='2004-04-02', field='interests', authorized=True, veto=veto))
        with self.assertRaises(Reject):
            submit('denied', veto=True, R=2)
        for key, ratings in [('PASS', {}), ('REVIEW', {'uncertain': True}), ('SEED', {'seed': True})]:
            self.assertEqual(submit(key, **ratings)['decision'], key)
        self.assertFalse(self.facts())
        response = submit('one', R=2)
        self.assertEqual(response['state'], 'accepted')
        self.assertEqual(response, submit('one', R=2))
        self.assertTrue(self.facts())
        with self.store.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM changes').fetchone()[0], 1)
            db.execute('DELETE FROM card_sources')
        self.assertEqual(submit('one', R=2)['state'], 'withdrawn')
        self.assertFalse(self.facts())
