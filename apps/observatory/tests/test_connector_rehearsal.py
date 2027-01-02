"""Notebook connector privacy, reversals and episode grouping."""
import json
import unittest
from dataclasses import replace

from fastapi.testclient import TestClient

from observatory import dreaming, learning, linked, memory_store, notebook
from episode_fidelity import Turn, group
from test_linked import LinkedSetup
from test_unified_recall import RehearsalScript, seed_unified


class Connector(LinkedSetup):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(linked.reader(self.reader)))
        self.path = '/local/v1/linked'
        self.headers = {'Authorization': 'Bearer ' + self.reader.token, 'Content-Type': 'application/json'}
        self.body = json.dumps(dict(self.pair, cue='Paper bird?'))

    def lookup(self, *, status=200, body=None, headers=None):
        result = self.client.post(self.path, content=self.body if body is None else body,
                                  headers=self.headers if headers is None else headers)
        self.assertEqual(result.status_code, status)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        if status == 200:
            self.assertEqual(result.json()['scope'], self.pair)
            self.assertNotIn('never-leak', result.text)
            return result.json()
        self.assertFalse(result.content)

    def test_strict_transport_and_revocation(self):
        self.assertIsNone(self.lookup()['cards'])
        for body in ('{', '[]', b'\xff', self.body.ljust(16385), '{"cue":"other",' + self.body[1:],
                     json.dumps(dict(self.pair, cue='Paper bird?', sessionKey='unrequested'))):
            self.lookup(status=403, body=body)
        for headers in ({}, dict(self.headers, Authorization='Bearer wrong'),
                        dict(self.headers, **{'Content-Type': 'text/plain'}),
                        [*self.headers.items(), ('Authorization', self.headers['Authorization'])]):
            self.lookup(status=403, headers=headers)
        for path in ('/api/v1/spaces/resolve', '/local/v1/observe'):
            self.assertEqual(self.client.post(path, headers=self.headers, content=self.body).status_code, 404)
        self.reader.token = None
        self.lookup(status=403)

    def test_correction_withdrawal_and_hidden_recall(self):
        seed_unified(self.store, 'fern')
        self.assertIn('indigo terrariums', json.dumps(self.lookup()['cards']['person']))
        self.assertTrue(self.put('corrected', 'never-leak: indigo field guides', replaces='topic'))
        pending = self.lookup()
        self.assertFalse(pending['cards']['person'])
        self.assertFalse(pending['memories'])
        worker = learning.Worker(self.store, RehearsalScript(), self.model)
        self.assertTrue(worker.step())
        dreaming.consolidate(worker)
        corrected = self.lookup()
        self.assertIn('indigo field guides', json.dumps(corrected['cards']['person']))
        self.assertNotIn('terrariums', json.dumps(corrected))
        memory_store.withdraw(self.store, 'corrected')
        withdrawn = self.lookup()
        self.assertFalse(withdrawn['cards']['person'])
        self.assertNotIn('field guides', json.dumps(withdrawn))
        self.assertNotIn('terrariums', json.dumps(withdrawn))
        with self.store.connection() as db:
            notebook.change(db, notebook.Control(action='hide', generation=0))
        hidden = self.lookup()
        self.assertIsNone(hidden['cards'])
        self.assertFalse(hidden['memories'] or hidden['mentions'])
        self.assertNotIn('binding', hidden)


class EpisodeGrouping(unittest.TestCase):
    def test_one_task_one_experience_with_a_correction_inside(self):
        turns = [Turn(str(i)) for i in range(100)]
        turns.insert(50, Turn("switch", correction=True))
        episodes = group(turns + turns)
        self.assertEqual(len(episodes), 1)
        only = next(iter(episodes.values()))
        self.assertEqual(len(only["sources"]), 101)
        self.assertEqual(only["review"], ["switch"])

    def test_no_backfill_cross_scope_or_failed_turn(self):
        a = Turn("before")
        turns = [a, Turn("paused", contribute=False), Turn("failed", delivered=False),
                 Turn("after", window="second-opt-in"), replace(a, agent="owl"),
                 replace(a, participant="fern"), replace(a, session="garden"),
                 Turn("personal", task="friendship")]
        episodes = group(turns)
        self.assertEqual(len(episodes), 6)
        self.assertEqual(sorted(row["sources"][0] for row in episodes.values()),
                         ["after", "before", "before", "before", "before", "personal"])
        self.assertTrue(all(len(row["sources"]) == 1 for row in episodes.values()))

    def test_relabelled_retry_cannot_reopen_a_paused_turn(self):
        with self.assertRaises(ValueError):
            group([Turn("same", contribute=False), Turn("same", window="second-opt-in")])
