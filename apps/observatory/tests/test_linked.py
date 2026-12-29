"""Explicit unified recall, scoped to the exact linked pair across channels."""
import json
import os
import time
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from observatory import identities, linked, spaces
from test_memory_first import Setup
from test_unified_recall import seed_unified


class LinkedSetup(Setup):
    def setUp(self):
        super().setUp()
        self.reader = linked.LinkedReader(self.root, 'stage', 'a' * 64, unified=True)
        self.web = dict(harness='openclaw', instance='stage', kind='human', external_id='profile')
        self.chat = dict(self.web, harness='discord', external_id='111111111111111111')
        self.observer = dict(self.web, kind='agent', external_id='writer')
        self.pair = dict(observer=self.observer, sender=self.web)
        self.sid = spaces.registry(self.root)[0]['id']
        for account, subject in ((self.web, 'fern'), (self.chat, 'fern'), (self.observer, 'kite')):
            identities.link(self.root, self.sid, identities.Link(account=account, subject=subject))

    def read(self, cue='paper', **changes):
        return self.reader.project(dict(self.pair, cue=cue) | changes)


class Linked(LinkedSetup):
    def test_explicit_mode_required_even_with_embeddings(self):
        for mode in (None, '', 'linked', 'reports', 'interpretations', 'cards', 'Unified', 'unified '):
            env = {} if mode is None else {'OBSERVATORY_RECALL': mode}
            with self.subTest(mode=mode), patch.dict(os.environ, env, clear=True):
                for url in ('', 'http://localhost'):
                    os.environ['OBSERVATORY_EMBED_URL'] = url
                    with self.assertRaisesRegex(ValueError, 'OBSERVATORY_RECALL=unified'):
                        linked.factory()
        for flags in ({}, {'cards': True}, {'interpretations': True}, {'unified': True, 'cards': True}):
            with self.subTest(flags=flags), self.assertRaises(TypeError):
                linked.LinkedReader(self.root, 'stage', 'a' * 64, **flags)
        with self.assertRaises(ValueError):
            linked.LinkedReader(self.root, 'stage', 'a' * 64, unified=False)

    def test_factory_and_private_boundary(self):
        env = dict(OBSERVATORY_CONFIG=str(self.root.config), OBSERVATORY_DATA=str(self.root.data),
                   OBSERVATORY_INSTANCE='stage', OBSERVATORY_LINK_TOKEN=self.reader.token,
                   OBSERVATORY_RECALL='unified')
        with patch.dict(os.environ, env, clear=True):
            app = linked.factory()
        path = '/local/v1/linked'
        query = dict(self.pair, cue='paper')
        headers = {'Authorization': 'Bearer ' + self.reader.token}
        with TestClient(app) as client:
            self.assertEqual(client.post(path, json=query).status_code, 403)
            self.assertEqual(client.post(path, json=self.pair, headers=headers).status_code, 403)
            self.assertEqual(client.post(path, json=dict(query, mode='cards'), headers=headers).status_code, 403)
            before = time.time_ns() // 1_000_000
            result = client.post(path, json=query, headers=headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        reply = result.json()
        expires = reply.pop('expiresAt')
        self.assertLess(before, expires)
        self.assertLessEqual(expires, time.time_ns() // 1_000_000 + 1000)
        self.assertEqual(reply, dict(scope=self.pair, cards=None, memories=[], mentions=[]))

    def test_channel_equivalence_and_unlink(self):
        seed_unified(self.store, 'fern')
        web, chat = self.read(), self.read(sender=self.chat)
        self.assertTrue(web['cards'] and web['memories'])
        for key in ('cards', 'memories', 'mentions'):
            self.assertEqual(web[key], chat[key])
        link = next(x for x in identities.listing(self.root, self.sid) if x['account'] == self.chat)
        identities.unlink(self.root, self.sid, identities.Unlink(subject='fern', id=link['id']))
        self.reader.semantic = Mock()
        for changes in [dict(sender=self.chat), dict(sender=dict(self.web, external_id='Finch')),
                        dict(observer=dict(self.observer, external_id='other'))]:
            result = self.read(**changes)
            self.assertEqual([result[k] for k in ('cards', 'memories', 'mentions')], [None, [], []])
            self.assertNotIn('binding', result)
        self.reader.semantic.query.assert_not_called()
        self.reader.semantic = None
        self.assertEqual(self.read()['memories'], web['memories'])

    def test_same_sender_separate_observers(self):
        seed_unified(self.store, 'fern')
        other = self.space('local-rook')
        sid = next(r['id'] for r in spaces.registry(self.root) if r['agent'] == 'local-rook')
        observer = dict(self.observer, external_id='rook')
        for account, subject in ((observer, 'local-rook'), (self.web, 'fern')):
            identities.link(self.root, sid, identities.Link(account=account, subject=subject))
        seed_unified(other, 'fern')
        for account, tag, hidden in [(self.observer, 'indigo', 'amber'), (observer, 'amber', 'indigo')]:
            result = self.read(observer=account)
            self.assertIn(tag + ' paper cranes', result['memories'][0]['value'])
            self.assertIn(tag + ' terrariums', json.dumps(result['cards']))
            self.assertNotIn(hidden, json.dumps(result))

    def test_reject_out_of_scope_and_malformed_queries_before_embedding(self):
        self.reader.semantic = Mock()
        for changes in [dict(observer=dict(self.observer, instance='elsewhere')),
                        dict(observer=dict(self.observer, harness='discord')),
                        dict(sender=dict(self.web, instance='elsewhere')),
                        dict(sender=dict(self.chat, kind='agent')), dict(sender=dict(self.web, harness='other')),
                        dict(cue='x' * 2001), dict(mentionCue='x' * 2001), dict(cue=None), dict(facts=[])]:
            self.assertIsNone(self.read(**changes))
        self.reader.semantic.query.assert_not_called()
