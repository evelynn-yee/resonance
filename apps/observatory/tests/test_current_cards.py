"""The content of three current cards, independent of message or search results."""
import unittest
from unittest.mock import patch

import test_linked
from observatory import cards, current_cards, identities, library, linked, spaces, understanding as u


class CurrentCards(unittest.TestCase):
    def setUp(self):
        self.e = e = test_linked.Linked()
        e.setUp()
        self.addCleanup(e.doCleanups)
        self.store = e.store
        self.reader = linked.LinkedReader(e.root, 'stage', 'a'*64, cards=True)
        self.pair = dict(observer=e.observer, sender=e.web)
        with self.store.connection() as db:
            self.keys = {kind: key for kind, key in db.execute('SELECT kind,id FROM library')}

    def read(self, **change):
        result = self.reader.project(self.pair | change)
        self.assertEqual(result['scope'], self.pair | change)
        self.assertEqual(set(result), {'scope', 'cards', 'expiresAt'})
        return result['cards']

    def add(self, kind, field, value, **change):
        self.e.key = self.keys[kind]
        return self.e.report(value, field=field, **change)

    def edit(self, kind, field, value, **changes):
        key = self.keys[kind]
        with self.store.connection() as db:
            version = db.execute('SELECT max(id) FROM changes WHERE card=? AND field=?', (key, field)).fetchone()[0]
            library.edit(db, key, library.Edit(field=field, previous=version or 0, value=value, **changes))

    def test_complete_scope_and_no_metadata(self):
        self.assertIsNone(self.read())
        self.assertIsNone(self.reader.project(dict(self.pair, cue='hello')))
        self.assertIsNone(self.e.reader.project(self.pair))
        self.add('soul', 'identity', 'A kite maker')
        self.add('relationship', 'trust', 'I can show unfinished sketches.')
        self.add('person', 'context', 'secret original')
        self.edit('person', 'context', 'Current wording')
        self.add('person', 'preferences', 'secret pending', review=True)
        items = [str(i) + ' — ' + '花'*760 + ' unless the wind is high' for i in range(6)]
        for item in [*items, items[-1]]:
            self.add('person', 'interests', item)
        for kind, field in [('soul','history'), ('relationship','shared_history'), ('relationship','changes')]:
            self.add(kind, field, 'secret history')
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='new', label='secret label', previous=0))
            self.e.key = db.execute("SELECT id FROM library WHERE kind='person' AND subject='new'").fetchone()[0]
        self.e.report('secret other person')
        expected = dict(soul={'identity':['A kite maker']}, person={'context':['Current wording'],
            'interests':items[::-1]}, relationship={'trust':['I can show unfinished sketches.']})
        self.assertEqual(self.read(), expected)
        self.assertEqual(self.read(sender=self.e.chat), expected)
        self.assertIsNone(self.read(sender=dict(self.e.web, external_id='new')))
        self.assertIsNone(self.read(observer=dict(self.e.observer, external_id='elsewhere')))
        with patch.object(current_cards, 'MAX_BYTES', 9000):
            self.assertIsNone(self.read())
        self.assertEqual(self.read(), expected)

    def test_validity_conflict_clear_and_withdrawal(self):
        job = self.add('person','interests','kites')['job']
        self.add('soul','likes','oranges')
        self.edit('soul','likes','lemon', valid_from='2999-01-01')
        self.add('relationship','trust','earlier')
        self.edit('relationship','trust','expired', valid_until='2006-01-01')
        self.add('person','context','unclear')
        self.edit('person','context','unclear', disputed=True)
        self.add('person','preferred_name','Wren')
        second = self.add('person','preferred_name','Finn')
        self.edit('person','preferred_name','Finn',proposal=second['id'])
        self.add('person','values','old')
        self.edit('person','values',None)
        self.assertEqual(self.read(), dict(soul={}, person={'interests':['kites']}, relationship={}))
        cards.withdraw(self.store, cards.Perspective(observer='kite',subject='fern'), job)
        self.assertIsNone(self.read())

    def test_approved_only_and_challenge(self):
        self.add('soul','identity','A lighthouse keeper')
        second = self.add('soul','identity','Chart maker')
        self.edit('soul','identity','Chart maker', proposal=second['id'])
        key = self.keys['soul']
        with self.store.connection() as db:
            _, info, _, _ = u.scope(db, key, 'identity')
        draft = u.Draft(decision='suggest', hypothesis='Navigation may matter to me.',
                        reason='secret explanation',citations=[1,2])
        with patch.object(u, 'suggest', return_value=draft):
            uid = u.run(self.store,key,u.Request(field='identity',context=info['context'],revision=None))['id']
        values = ['Chart maker', 'A lighthouse keeper']
        self.assertEqual(self.read()['soul']['identity'], values)
        with self.store.connection() as db:
            u.review(db, key, uid, u.Review(action='approve'))
        self.assertEqual(self.read()['soul']['identity'], values + [{'tentative':draft.hypothesis}])
        with self.store.connection() as db:
            db.execute('''INSERT INTO reconsiderations(prior,snapshot,created,model,reading,citations,verdict,reason)
                          VALUES(?, 's','today','demo','other','[]','different','review')''', (uid,))
        self.assertEqual(self.read()['soul']['identity'], values)

    def test_no_lens_support_or_development_history(self):
        self.add('relationship','comfort','A quiet walk suits me.')
        original = u.attach
        def lenses(db, data):
            attached = original(db,data)
            relationship = next(c for c in attached['cards'] if c['kind']=='relationship')
            for field, view in relationship['lenses'].items():
                view['current'] = [{'value':'secret support'}]
                view['understanding'] = {'approved':dict(id=1, hypothesis='My '+field, reason='private')}
            return attached
        with patch.object(u,'attach',side_effect=lenses):
            self.assertEqual(self.read()['relationship'],dict(comfort=['A quiet walk suits me.'],
                enduring=[{'tentative':'My enduring'}],atmosphere=[{'tentative':'My atmosphere'}]))

    def test_relink_during_snapshot(self):
        self.add('soul','values','patience')
        real = current_cards.project
        def unlink(db, match):
            result = real(db,match)
            identities.unlink(self.e.root,self.e.sid,identities.Unlink(subject='fern',id=match.links[1]))
            identities.link(self.e.root,self.e.sid,identities.Link(account=self.e.web,subject='fern'))
            return result
        with patch.object(current_cards,'project',side_effect=unlink):
            self.assertIsNone(self.reader.project(self.pair))
