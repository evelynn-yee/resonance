"""Offline unified-reader checks and invented fixtures for both SDK rehearsals."""
import json

from observatory import dreaming, identities, learning, linked, spaces
from observatory.fields import PROJECTED as FIELDS
from observatory import memory_store as ms
from test_memory_first import Map, Script, Setup


class RehearsalScript(Script):
    def interpret(self, text, perspective):
        return text.removeprefix('never-leak: ')

    def reflect(self, kind, field, items, *, checkpoint):
        checkpoint()
        if field != {'soul': 'values', 'person': 'interests', 'relationship': 'trust'}[kind]:
            return None
        item = items[-1]
        text = item['value']
        if kind == 'soul':
            text = f'I seem to value {text}. I am still exploring what that means.'
        return text, [item['id']]


def seed_unified(store, partner):
    """Use real receipts, worker, support edges and dreamed cards."""
    with store.connection() as db:
        observer = ms.steward(db)
    tag = 'amber' if observer == 'local-rook' else 'indigo'
    for event, view, value in [('story', 'person', 'paper cranes'), ('topic', 'person', 'terrariums'),
                               ('value', 'self', 'candor'), ('trust', 'relationship', 'mutual candor is possible')]:
        if not ms.enqueue(store, event=event, subject=observer if view == 'self' else partner,
                          text=f'never-leak: {tag} {value}', perspective=view, scope='synthetic',
                          authorized=True, origin='user' if view == 'person' else 'self'):
            raise AssertionError('Synthetic receipt was not accepted')
    worker = learning.Worker(store, RehearsalScript(), Map())
    while worker.step():
        pass
    if dreaming.consolidate(worker) != 3:
        raise AssertionError('Missing synthetic cards')


class Unified(Setup):
    def setUp(self):
        super().setUp()
        self.instance = 'z' * 80
        self.sender = dict(harness='openclaw', instance=self.instance, kind='human', external_id='🐦' * 200)
        self.observer = dict(self.sender, kind='agent', external_id='🌙' * 200)
        self.pair = dict(observer=self.observer, sender=self.sender)
        sid = spaces.registry(self.root)[0]['id']
        for who, account in [('kite', self.observer), ('fern', self.sender)]:
            identities.link(self.root, sid, identities.Link(subject=who, account=account))
        self.reader = linked.LinkedReader(self.root, self.instance, 'a' * 64, unified=True)

    def test_only_screened_memory_and_current_dreams_are_visible(self):
        query = dict(self.pair, cue='Paper bird?')
        empty = self.reader.project(query)
        self.assertIsNone(empty['cards'])
        self.assertFalse(empty['memories'])
        self.assertTrue(self.put('held', 'unsure never-leak: paper flowers'))
        seed_unified(self.store, 'fern')
        held = self.reader.project(query)
        self.assertNotIn('never-leak', json.dumps(held))
        self.assertFalse(held['cards']['person'])
        self.assertFalse(held['memories'])
        ms.withdraw(self.store, 'held')
        answer = self.reader.project(query)
        self.assertNotIn('never-leak', json.dumps(answer))
        self.assertEqual(answer['cards']['soul'], {'values': [
            {'tentative': 'I seem to value indigo candor. I am still exploring what that means.'}]})
        self.assertEqual(answer['cards']['person'], {'interests': [{'tentative': 'indigo terrariums'}]})
        self.assertEqual(answer['memories'], [{'kind': 'interpretation', 'value': 'About the speaker: indigo paper cranes'}])
        ms.withdraw(self.store, 'topic')
        self.assertFalse(self.reader.project(query)['cards']['person'])
        ms.withdraw(self.store, 'story')
        self.assertFalse(self.reader.project(query)['memories'])

    def card(self, subject, view, fields, text=None):
        event = f'{subject}-{view}'
        text = text or next(iter(fields.values()))
        self.assertTrue(self.put(event, text, subject=subject, perspective=view,
                                 origin='user' if view == 'person' else 'self'))
        vector = ms.Vector.make(self.model, [1, 0])
        with self.store.connection() as db:
            db.execute("UPDATE experiences SET state='kept' WHERE event=?", (event,))
            ref = ms.add(db, subject, view, 'interpretation', text, vector, event=event)
            body = json.dumps(dict(fields=fields, citations={field: [ref] for field in fields}, inputs=[ref]))
            ms.add(db, subject, view, 'card', body, vector, sources=[ref])

    def test_cited_paragraph_is_not_another_searchable_observation(self):
        paragraph = 'They may enjoy miniature landscapes. Glass gardens seem especially appealing.'
        self.card('fern', 'person', {'interests': paragraph}, text='Tends a terrarium')
        answer = self.reader.project(dict(self.pair, cue='Miniature landscapes?'))
        self.assertEqual(answer['cards']['person'], {'interests': [{'tentative': paragraph}]})
        self.assertEqual(answer['memories'], [])
        answer = self.reader.project(dict(self.pair, cue='Terrarium?'))
        self.assertEqual(answer['memories'], [dict(kind='interpretation', value='About the speaker: Tends a terrarium')])
        self.assertNotIn('citations', json.dumps(answer))
        self.assertNotIn('salience', json.dumps(answer))

    def test_name_cannot_bridge_speakers(self):
        from observatory.recall import named
        people = [dict(subject='third', label='Paper Kite', aliases=[])]
        self.assertEqual(named(people, ['Hi', 'Ask Paper\nKite is ready'], set()), ([], False))
        self.assertEqual(named(people, ['Hi', 'Ask Paper Kite\nGood idea'], set()), (['third'], True))

    def test_hidden_history_cannot_select_unrelated_person_card(self):
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='lark', label='Lark', previous=0))
        self.card('lark', 'relationship', {'shared_history': 'discarded history'})
        self.card('lark', 'person', {'interests': 'stars'})
        ms.reindex(self.store, self.model)
        self.reader.semantic = self.model
        self.assertFalse(self.reader.project(dict(self.pair, cue='Who remembers history?'))['mentions'])
        result = self.reader.project(dict(self.pair, cue='Who likes stars?'))
        self.assertEqual(result['mentions'], [dict(label='Lark', person={'interests': [{'tentative': 'stars'}]},
                                                    relationship={})])
        self.assertFalse(result['memories'])
        self.assertIsNone(result['cards'])

    def test_full_response_budget_keeps_standing_cards_whole(self):
        from fastapi.testclient import TestClient
        with self.store.connection() as db:
            db.execute('UPDATE notebook SET capture=1')
            spaces.identify(db, spaces.Identity(subject='lark', label='Lark', previous=0))
        for kind, fields in FIELDS.items():
            self.card('kite' if kind == 'soul' else 'fern', 'self' if kind == 'soul' else kind,
                      dict.fromkeys(fields, '"' * 800))
        self.card('lark', 'person', dict.fromkeys(FIELDS['person'], '\\' * 800))
        with TestClient(linked.reader(self.reader)) as app:
            response = app.post('/local/v1/linked', json=dict(self.pair, cue='Lark?'),
                                headers={'Authorization': 'Bearer ' + self.reader.token})
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(response.content), 65536)
        result = response.json()
        self.assertEqual(result['scope'], self.pair)
        self.assertRegex(result['binding'], '^[a-f0-9]{64}$')
        self.assertIsInstance(result['expiresAt'], int)
        self.assertFalse(result['mentions'])
        for kind, fields in FIELDS.items():
            self.assertEqual(result['cards'][kind], {k: [{'tentative': '"' * 800}] for k in fields})
