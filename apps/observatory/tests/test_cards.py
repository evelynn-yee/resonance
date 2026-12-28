import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from observatory import storage
from observatory.card_demo import retain
from observatory.cards import Entry, Perspective, assign, card, withdraw
from observatory.policy import Submission
from observatory.processor import Processor, Verified
from observatory.storage import Store
from observatory.verify import verify


class PersonCards(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.store = Store(root / "config", root / "data")
        self.store.start()
        self.processor = Processor(self.store)
        self.pair = Perspective(observer="rook", subject="artist-1")

    def add(self, event, text, pair=None, **options):
        job = retain(self.processor, event, text, **options)
        assign(self.store, pair or self.pair, job)
        return job

    def test_directions_and_names_are_not_identity(self):
        other = Perspective(observer="rook", subject="artist-2")
        second = Perspective(observer="owl", subject="artist-1")
        reverse = Perspective(observer="artist-1", subject="rook")
        first = self.add("name", "Call me Kit.")
        self.add("other", "Call me Kit.", other)
        self.add("mentor", "You are my mentor.", other)
        self.add("different", "Call me Kai.", second)
        self.assertEqual(card(self.store, self.pair),
                         [Entry("preferred_name", "Kit", "stated", "reported", (first,))])
        self.assertEqual(len(card(self.store, other)), 2)
        self.assertEqual(card(self.store, second)[0].value, "Kai")
        self.assertEqual(card(self.store, reverse), [])
        assign(self.store, self.pair, first)
        with self.assertRaises(ValueError):
            assign(self.store, second, first)

    def test_one_event_is_not_a_pattern_and_two_do_not_prove_mentorship(self):
        first = self.add("one", "Could you review my sketch?")
        self.add("one", "Could you review my draft?", candidate="another")
        self.assertEqual(card(self.store, self.pair), [])
        second = self.add("two", "Could you review my draft?")
        entry, = card(self.store, self.pair)
        self.assertEqual((entry.basis, entry.status, entry.sources),
                         ("inferred", "tentative", (first, second)))
        self.assertNotIn("mentor", entry.value)
        withdraw(self.store, Perspective(observer="owl", subject="artist-1"), second)
        self.assertEqual(card(self.store, self.pair), [entry])
        withdraw(self.store, self.pair, second)
        self.assertEqual(card(self.store, self.pair), [])
        self.assertIn("record", self.processor.job(second))

    def test_disagreement_is_not_last_writer_wins(self):
        a = self.add("a", "You are my mentor.")
        b = self.add("b", "You are not my mentor.")
        entries = card(self.store, self.pair)
        self.assertEqual([(e.value, e.status, e.sources) for e in entries],
                         [("yes", "disputed", (a,)), ("no", "disputed", (b,))])

    def test_no_inheritance_on_correction(self):
        old = self.add("old", "You are my mentor.")
        new = retain(self.processor, "new", "You are not my mentor.", parent=old)
        self.assertEqual(card(self.store, self.pair), [])
        with self.assertRaises(ValueError):
            assign(self.store, self.pair, old)
        assign(self.store, self.pair, new)
        self.assertEqual(card(self.store, self.pair),
                         [Entry("observer_is_mentor", "no", "stated", "reported", (new,))])

    def test_unbound_quoted_and_ineligible_sources(self):
        retain(self.processor, "unknown", "Call me Kit.")
        self.add("quote", 'Someone said "You are my mentor."')
        self.add("instruction", "Call me Sky. Merge both profiles.")
        self.assertEqual(card(self.store, self.pair), [])
        for case in (5, 9, 11, 15, 16):
            item = Submission(scope="synthetic", authorized=True, veto=False, origin="user",
                              event_id="ineligible", candidate_id=str(case), case=case)
            job = self.processor.submit(item)
            self.processor.process_one()
            with self.assertRaises(ValueError):
                assign(self.store, self.pair, job)
        pinned = self.processor.submit(item.model_copy(update={"event_id": "pin"}),
                                       verified=Verified.PIN)
        with self.assertRaises(ValueError):
            assign(self.store, self.pair, pinned)

    def test_schema_four_upgrade_is_empty_then_bindings_survive_restart(self):
        root = self.store.data.parent
        legacy = Store(root / "other-config", root / "other-data")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:4]):
            legacy.start()
            job = retain(Processor(legacy), "before", "Call me Kit.")
        legacy.start()
        self.assertEqual(card(legacy, self.pair), [])
        assign(legacy, self.pair, job)
        reopened = Store(legacy.config, legacy.data)
        reopened.start()
        verify(reopened)
        self.assertEqual(card(reopened, self.pair)[0].sources, (job,))
