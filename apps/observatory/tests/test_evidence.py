"""Original observations, not echoes, support an understanding."""
import unittest

import test_linked
from observatory import library, spaces, understanding
from observatory.processor import Reject


class Evidence(unittest.TestCase):
    setUp = test_linked.Linked.setUp
    facts = test_linked.Linked.facts
    report = test_linked.Linked.report

    def snapshot(self):
        with self.store.connection() as db:
            return understanding.attach(db, library.snapshot(db))

    def test_duplicate_event_across_dimensions(self):
        with self.store.connection() as db:
            self.key = db.execute("SELECT id FROM library WHERE kind='relationship'").fetchone()[0]
        for i, field in enumerate(('comfort', 'trust')):
            self.report('First impression '+field, field=field, event_id='one', experienced=f'2002-01-0{i+1}')
        def view():
            return next(c for c in self.snapshot()['cards'] if c['id'] == self.key)['lenses']['enduring']
        self.assertEqual(view()['available'], 1)
        self.assertEqual(len(view()['current']), 1)
        self.assertNotIn('understanding', view())
        self.report('A new experience', event_id='two', field='trust', experienced='2002-02-01', stimulus='reminder')
        self.assertIn('understanding', view())
        data = self.snapshot()
        self.assertEqual(len(set(understanding.roots(data).values())), 2)
        self.assertEqual(data['sources'][0]['stimulus'], 'reminder')

    def test_copies_never_become_evidence(self):
        def put(kind, **kw):
            args = dict(source_kind=kind, event_id='one', scope='personal', text='paper maps', field='interests',
                        experienced='2001-01-01', authorized=True, veto=False,
                        score=dict(E=2,R=0,P=0,D=0,N=0,V=0,F=0,challenge=False,uncertain=False,seed=False,why='example'))
            return spaces.remember(self.store, self.key, spaces.Observation(**(args | kw)))
        for kind in ('profile','assistant','retrieval','summary','reflection'):
            self.assertEqual(put(kind)['decision'], 'DERIVED')
        with self.assertRaises(Reject):
            put('self')
        with self.assertRaises(Reject):
            put('profile', veto=True)
        with self.store.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0], 0)
        direct = put('user')
        self.assertEqual(direct, put('user'))
        with self.assertRaises(Reject):
            put('user', stimulus='spontaneous')
        self.assertEqual(len(self.snapshot()['sources']), 1)

    def test_shortened_statement_is_not_a_new_quote(self):
        self.report('paper maps only for hikes', event_id='one')
        with self.store.connection() as db:
            grant = library.sources(db)[0]['grant_id']
            rid = db.execute("""INSERT INTO readings(card,grant_id,started,model,state,field,value,basis)
                VALUES(?,?,'2099','fixture','pending','interests','paper maps','stated')""", (self.key,grant)).lastrowid
            library.edit(db, self.key, library.Edit(field='interests',previous=0,proposal=rid,value='paper maps'))
        self.assertEqual([f['value'] for f in self.facts()], ['paper maps only for hikes'])
        self.assertEqual(len(set(understanding.roots(self.snapshot()).values())), 1)

    def test_distinguish_repetition_from_direct_support(self):
        from observatory import rejections
        from unittest.mock import patch
        def submit(event,kind='profile',text='paper maps',**kw):
            args = dict(source_kind=kind,event_id=event,scope='personal',text=text,field='interests',
                        experienced='2001-01-01',authorized=True,veto=False,
                        score=dict(E=2,R=0,P=0,D=0,N=0,V=0,F=0,challenge=False,uncertain=False,seed=False,why='example'))
            return spaces.remember(self.store,self.key,spaces.Observation(**(args | kw)))
        def rows():
            with self.store.connection() as db:
                return rejections.listing(db,library.snapshot(db))
        with self.assertRaises(Reject):
            submit('a',veto=True)
        self.assertFalse(rows())
        with patch.object(rejections,'LIMIT',3):
            for event in ('a','a','b'):
                submit(event)
            submit('a','assistant')
            row, = rows()
            self.assertEqual((row['events'],row['direct'],row['exact']),(2,0,0))
            self.assertEqual(row['origins'],dict(profile=2,assistant=1))
            self.assertEqual(self.facts(), [])
            submit('real','user')
            self.assertEqual(rows()[0]['exact'],1)
            submit('new',text='paper planes')
            self.assertEqual(rows()[0]['value'],'paper planes')
            self.assertEqual(rows()[1]['origins'],dict(profile=1,assistant=1))
            with self.store.connection() as db:
                db.execute('DELETE FROM card_sources')
            self.assertEqual(rows()[1]['originals'],[])
