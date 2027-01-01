"""Synthetic journal boundaries. The scripted judge is not a model quality test."""
import json
import unittest
from unittest.mock import Mock, patch

from observatory import (dreaming, hybrid, incremental, journal, learning, llama,
                         memory_inference as mi, memory_models as mm, memory_store as ms, verify)
from observatory.fields import FOUNDATIONS
from test_memory_first import Script, Setup


def note(text, *refs, verdict='supported'):
    return dict(value=text, citations=list(refs), verdict=verdict)


def scripted(test, generate, **options):
    test.enterContext(patch.dict('os.environ', clear=True, LLAMA_ORIGIN='http://localhost'))
    profile = llama.Profile(url='http://localhost', model='local', context=16384)
    role = mi.Interpreter(provider='llama', model='organizer')
    return (incremental.Models if options else mm.Models)(role, profile, generate=generate, **options)


class Distinct(unittest.TestCase):
    def setUp(self):
        self.entries = [note('The human requested brief replies.', 7, 2),
                        note('The human asked for short answers.', 2, 7),
                        note('The human requested brief replies in French.', 7, 2)]
        self.send = Mock(return_value='{"duplicates":[{"earlier":1,"later":2}]}')
        self.model = scripted(self, self.send)

    def test_same_evidence_paraphrase_keeps_original_numbers_and_details(self):
        before = json.dumps(self.entries)
        checkpoint = Mock()
        output = journal.distinct(self.entries, self.model, checkpoint)
        self.assertEqual([n for n, _ in output], [1, 3])
        self.assertIs(output[1][1], self.entries[2])
        self.assertEqual(json.dumps(self.entries), before)
        checkpoint.assert_called_once_with()
        role, prompt, payload, _ = self.send.call_args.args
        self.assertEqual(role, self.model.role)
        self.assertTrue(prompt.endswith(journal.EQUIVALENT))
        self.assertEqual(payload, dict(entries=[dict(number=i, text=n['value'])
                                              for i, n in enumerate(self.entries, 1)]))

    def test_local_exclusions_even_with_an_overeager_judge(self):
        entries = [self.entries[0], note(self.entries[0]['value'], 8),
                   note(self.entries[0]['value'], 7, 2, verdict='reflection')]
        entries.extend(note(text, 7, 2) for text in [
            'The assistant requested brief replies.', 'The human now prefers long replies.',
            'The human changed to short replies.', 'The human requested brief replies except at work.',
            'The human did not request brief replies.', 'The human never requested brief replies.',
            'The human prefers short replies only in chat.', 'The human may prefer brief replies.',
            'The human requested 3 brief replies.', 'The human requested brief replies?',
            'The human granted permission to post replies.', 'The human stopped sharing replies.'])
        self.assertEqual(journal.distinct(entries, self.model, None), list(enumerate(entries, 1)))
        self.send.assert_not_called()

    def test_abstention_and_no_transitive_hiding(self):
        for links, expected in [([], [1, 2, 3]), ([(2, 3), (1, 2)], [1, 3])]:
            self.send.return_value = json.dumps(dict(duplicates=[dict(earlier=a, later=b) for a, b in links]))
            self.assertEqual([i for i, _ in journal.distinct(self.entries, self.model, None)], expected)

    def test_literal_extra_detail_vetoes_an_overconfident_match_in_both_directions(self):
        entries = [self.entries[0], self.entries[2]]
        for order in (entries, entries[::-1]):
            self.assertEqual(journal.distinct(order, self.model, None), list(enumerate(order, 1)))

    def test_reversing_roles_is_not_a_paraphrase(self):
        entries = [note('I saw Fern teach Kite.', 1), note('I saw Kite teach Fern.', 1)]
        self.assertEqual(journal.distinct(entries, self.model, None), list(enumerate(entries, 1)))

    def test_invalid_judgement_fails_instead_of_filtering(self):
        for links in [[(2, 1)], [(1, 1)], [(1.0, 2)], [(1, 4)], [(1, 3), (2, 3)]]:
            self.send.return_value = json.dumps(dict(duplicates=[dict(earlier=a, later=b) for a, b in links]))
            with self.subTest(links=links), self.assertRaises(ValueError):
                journal.distinct(self.entries, self.model, None)

    def test_batched_calls_use_reflection_budget(self):
        model = scripted(self, self.send, policy=incremental.Policy('fixture', 2, 1), hybrid=True)
        with self.assertRaises(incremental.DreamBudgetExceeded), model.cycle('synthetic'):
            model.select('fern')
            journal.distinct(self.entries * mm.MAX_BATCH, model, lambda: None)
        self.assertEqual(model.calls, 1)
        self.assertEqual(len(self.send.call_args.args[2]['entries']), mm.MAX_BATCH)


class Recovery(Setup):
    def setUp(self):
        super().setUp()
        self.worker = learning.Worker(self.store, Script(), self.model)
        for event, text in [('a', 'I drew a chart.'), ('b', 'I folded a map.'), ('c', 'I drew a circle.')]:
            self.assertTrue(self.put(event, text, subject='kite', perspective='self', origin='self'))
            self.worker.step()
        self.items = self.snapshot()
        self.a, self.b, self.c = self.items
        self.keep = note('I sketched a chart.', self.a)
        self.mixed = note('I drew a chart and folded a map.', self.a, self.b)

    def snapshot(self):
        with self.store.connection() as db:
            return dreaming._snapshot(db)['kite', 'self']

    def publish(self, notes):
        with self.store.connection() as db:
            ms.retire(db, ms.active(db, 'kite', 'self', ('card',)))
            card = dict(fields=dict.fromkeys(FOUNDATIONS['soul']), citations={}, inputs=list(self.items))
            if notes is not None:
                card.update(journal=notes, themes={})
            return ms.add(db, 'kite', 'self', 'card', json.dumps(card), self.worker.vector('fixture'),
                          sources=list(self.items))

    def recover(self, items):
        with self.store.connection() as db:
            return journal.recover(db, 'kite', 'self', items)

    def test_only_wholly_surviving_entries_even_with_stale_snapshot(self):
        self.publish([self.keep, self.mixed, note('I folded a map.', self.b)])
        self.assertEqual(self.recover(self.items), [])
        self.assertTrue(self.put('b2', 'I drew a map.', subject='kite', perspective='self',
                                 origin='self', replaces='b'))
        self.worker.step()
        self.assertEqual(self.recover(self.items), [self.keep])
        self.assertEqual(self.recover(self.snapshot()), [self.keep])
        self.assertEqual(self.recover({self.c: self.items[self.c]}), [])
        with self.store.connection() as db:
            self.assertFalse(journal.recover(db, 'fern', 'person', self.items))
            self.assertFalse(journal.recover(db, 'kite', 'relationship', self.items))
            self.assertFalse(ms.active(db, 'kite', 'self', ('card',)))
        verify.verify(self.root)

    def test_latest_revision_only_no_fallback_after_deletion(self):
        self.publish([self.keep])
        self.publish([self.mixed])
        ms.withdraw(self.store, 'b')
        self.assertEqual(self.recover(self.snapshot()), [])

    def test_classic_revision_is_also_a_fence(self):
        self.publish([self.keep])
        self.publish(None)
        ms.withdraw(self.store, 'b')
        self.assertEqual(self.recover(self.snapshot()), [])

    def test_retiring_card_alone_is_not_a_withdrawal(self):
        card = self.publish([self.keep])
        with self.store.connection() as db:
            ms.retire(db, [card])
        self.assertEqual(self.recover(self.snapshot()), [])

    def test_corrupt_lineage_cannot_seed_recovery(self):
        self.publish([note('I drew a chart.', True)])
        ms.withdraw(self.store, 'b')
        with self.assertRaisesRegex(RuntimeError, 'lineage'):
            self.recover(self.snapshot())

    def test_dream_reviews_survivors_against_originals_and_uncited_exceptions(self):
        changed = note('I may enjoy drawing.', self.a, verdict='reflection')
        veto = note('I drew charts exclusively.', self.a)
        unsupported = note('I drew a tree.', self.a)
        self.publish([self.keep, self.mixed, changed, veto, unsupported])
        ms.withdraw(self.store, 'b')
        checks = []

        def generate(role, prompt, payload, schema):
            self.assertNotIn('folded a map', str(payload))
            if 'passages' in schema['properties']:
                return '{"passages":null}'
            if 'questions' in payload:
                return json.dumps(dict.fromkeys(payload['questions']))
            if 'groups' in schema['properties']:
                self.assertEqual(payload['entries'], [dict(number=1, text=self.keep['value'])])
                return '{"groups":[{"title":"Charts","members":[1]}]}'
            if 'selected' in schema['properties']:
                return '{"selected":[]}'
            self.assertEqual(payload['question'], hybrid.JOURNAL)
            answer = payload['answer']
            omission = prompt.endswith(mm.CHECK_OMISSION)
            key = self.c if omission else self.a
            self.assertEqual(payload['items'], [dict(id=key, value=self.items[key]['value'])])
            checks.append((answer, key))
            reject = answer == unsupported['value'] or (omission and answer == veto['value'])
            return json.dumps(dict(verdict='unsupported' if reject else 'supported'))

        self.worker.models = scripted(self, generate)
        with patch.object(self.worker.models, 'score', return_value=(50, False)):
            self.assertEqual(dreaming.consolidate(self.worker), 1)
        for entry in [self.keep, changed, veto, unsupported]:
            self.assertIn((entry['value'], self.a), checks)
        for entry in [self.keep, veto]:
            self.assertIn((entry['value'], self.c), checks)
        with self.store.connection() as db:
            current, = ms.active(db, 'kite', 'self', ('card',)).values()
        body = json.loads(current['body'])
        self.assertEqual(body['journal'], [self.keep])
        self.assertEqual(set(body['inputs']), {self.a, self.c})
        verify.verify(self.root)
