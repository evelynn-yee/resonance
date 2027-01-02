"""Offline embedding transport and bounded single-query unified recall."""
import json
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from observatory import llama, memory_store, semantic
from test_linked import LinkedSetup
from test_unified_recall import seed_unified


class SemanticRecall(LinkedSetup):
    def setUp(self):
        super().setUp()
        seed_unified(self.store, 'fern')
        profile = llama.Profile(url='http://localhost', model=self.model.profile.model)
        self.model = semantic.Semantic(profile, 150, key='fixture', revision=memory_store.revision(self.model), timeout=.25)
        self.addCleanup(self.model.client.close)
        self.reader.semantic = self.model

    def test_only_current_cue_embedded_once(self):
        with patch.object(self.model, 'embed', return_value=[(1., 0.)]) as embed:
            answer = self.read('origami', mentionCue='previous conversation')
            self.assertEqual(answer['memories'], [dict(kind='interpretation', value='About the speaker: indigo paper cranes')])
            self.assertFalse(self.read('you and the')['memories'])
            self.assertFalse(self.read('origami', sender=dict(self.web, external_id='unknown'))['memories'])
            embed.assert_called_once_with(['origami'])

    def test_revision_mismatch_uses_only_words_and_cards(self):
        with patch.object(self.model, 'embed', return_value=[(1., 0.)]), \
                patch.object(self.model, 'revision', 'different-revision'):
            self.assertFalse(self.read('origami')['memories'])
            self.assert_fallback(self.read('paper'))

    def assert_fallback(self, result):
        self.assertEqual([m['value'] for m in result['memories']], ['About the speaker: indigo paper cranes'])
        self.assertEqual(result['cards']['person'], {'context': [{'tentative': 'indigo terrariums'}]})

    def test_timeout_busy_and_cooldown(self):
        self.model.budget = .04
        release = threading.Event()

        def stall(texts):
            release.wait(2)
            return [(0., 1.)]

        with patch.object(self.model, 'embed', side_effect=stall) as embed:
            try:
                start = time.monotonic()
                self.assert_fallback(self.read())
                self.assertLess(time.monotonic() - start, .25)
                self.assertGreater(self.model.retry, time.monotonic())
                self.assert_fallback(self.read())
                self.model.retry = 0  # Even after cooldown, do not queue behind a busy worker.
                self.assert_fallback(self.read())
                embed.assert_called_once_with(['paper'])
            finally:
                release.set()

    def test_outage_and_expired_query(self):
        with patch.object(self.model, 'embed', side_effect=ConnectionError) as embed:
            self.assertIsNone(self.model.query('late', time.monotonic() - 1))
            embed.assert_not_called()
            self.assert_fallback(self.read())
            self.assertGreater(self.model.retry, time.monotonic())
            self.assertFalse(self.read('origami')['memories'])
            embed.assert_called_once_with(['paper'])

    def test_withdraw_during_embedding(self):
        def withdraw(texts):
            memory_store.withdraw(self.store, 'story')
            return [(1., 0.)]

        with patch.object(self.model, 'embed', side_effect=withdraw):
            answer = self.read()
        # The dream depended on both sources. Only the surviving interpretation remains.
        self.assertEqual(answer['memories'], [dict(kind='interpretation', value='About the speaker: indigo terrariums')])
        self.assertFalse(answer['cards']['person'])
        self.assertTrue(answer['cards']['soul'])


class Embeddings(unittest.TestCase):
    def test_batch_embedding_normalizes_and_restores_input_order(self):
        def respond(request):
            self.assertEqual(request.method, 'POST')
            self.assertEqual(request.url.path, '/v1/embeddings')
            self.assertEqual(json.loads(request.content), dict(input=['a', 'b'], model='fixture-map'))
            return httpx.Response(200, json=dict(model='fixture-map', data=[
                dict(index=1, embedding=[0, 2]), dict(index=0, embedding=[3, 4])]))

        model = semantic.Semantic(llama.Profile(url='http://localhost', model='fixture-map'),
                                  key='fixture', revision='llama:fixture', timeout=.25)
        self.addCleanup(model.client.close)
        with httpx.Client(transport=httpx.MockTransport(respond)) as client, patch.object(model, 'client', client):
            self.assertEqual(model.embed(['a', 'b']), [(0.6, 0.8), (0., 1.)])

    def test_invalid_vectors(self):
        for v in ([0, 0], [float('nan'), 1], [True, 1], [1], ['1', 2]):
            with self.assertRaises(ValueError):
                semantic.vectors(dict(model='m', data=[dict(index=0, embedding=v)]), 'm', 1)
        good = dict(index=0, embedding=[1, 0])
        for data in ([good, good], [good, dict(index=1, embedding=[1, 0, 0])], [good]):
            with self.assertRaises(ValueError):
                semantic.vectors(dict(model='m', data=data), 'm', 2)
