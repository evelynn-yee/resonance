import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from observatory import interpret, library, storage
from observatory.card_demo import retain
from observatory.processor import Processor, Reject
from observatory.verify import verify


class Timeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = storage.Store(Path(temp.name)/"config", Path(temp.name)/"data")
        self.store.start()
        self.processor = Processor(self.store)
        self.person = library.NewCard(observer="rook", subject="kit", kind="person")
        with self.store.connection() as db:
            self.key = library.ensure(db, self.person)

    def card(self, day=None):
        with self.store.connection() as db:
            if day:
                with patch.object(library, "now", return_value=day):
                    data = library.snapshot(db)
            else:
                data = library.snapshot(db)
        return next(c for c in data["cards"] if c["id"] == self.key)

    def put(self, value, field="interests", fact=None, **kw):
        kw.setdefault("previous", self.card()["versions"].get(field, 0))
        edit = library.Edit(field=field, fact=fact, value=value, **kw)
        with self.store.connection() as db:
            library.edit(db, self.key, edit)
        return self.card()["history"][0]

    def test_calendar_and_late_arrival(self):
        self.put("Woodcuts", valid_from="2024-03-01")
        self.put("Ink", valid_from="2024-02-27", valid_until="2024-02-29")
        self.put("Prints", disputed=True)
        feb = self.card("2024-02-29")["timeline"]["interests"]
        self.assertEqual(feb["summary"], "Ink")
        self.assertEqual(feb["upcoming"][0]["value"], "Woodcuts")
        self.assertEqual(feb["disputed"][0]["value"], "Prints")
        mar = self.card("2024-03-01")["timeline"]["interests"]
        self.assertEqual(mar["summary"], "Woodcuts")
        self.assertEqual(mar["past"][0]["value"], "Ink")
        self.assertNotIn("Woodcuts", feb["summary"])
        with self.assertRaises(ValueError):
            self.put("Bad", valid_from="2023-02-29")
        with self.assertRaises(ValueError):
            self.put("Bad", valid_from="2024-04-01", valid_until="2024-03-31")

    def test_revision_clear_and_concurrency(self):
        a = self.put("Drafting", valid_from="2024-01-01")
        b = self.put("Sketches")
        with self.assertRaises(Reject):
            self.put("Stale", fact=a["fact"], previous=a["id"])
        with self.assertRaises(Reject):
            self.put("Wrong field", field="preferences", fact=b["fact"])
        a2 = self.put("Maps", fact=a["fact"])
        self.assertEqual(a["recorded"], a2["recorded"])
        self.assertEqual(a2["valid_from"], "2024-01-01")
        self.assertEqual(self.card()["timeline"]["interests"]["summary"], "Maps · Sketches")
        self.put(None, fact=a["fact"])
        self.store.start()
        self.assertEqual(self.card()["timeline"]["interests"]["summary"], "Sketches")
        self.assertEqual(len(self.card()["history"]), 4)
        with self.assertRaises(Reject):
            self.put("Revive", fact=a["fact"])

    def test_disagreement_is_not_last_writer_wins(self):
        a = self.put("Kit", "preferred_name")
        self.put("Brook", "preferred_name")
        view = self.card()["timeline"]["preferred_name"]
        self.assertTrue(view["conflict"])
        self.assertEqual(len(view["disputed"]), 2)
        self.assertFalse(view["current"])
        self.put("Kit", "preferred_name", a["fact"], valid_until="2000-01-01")
        self.assertEqual(self.card()["timeline"]["preferred_name"]["summary"], "Brook")

    def test_same_wording_independent_support_and_withdrawal(self):
        grants = []
        for event in ("intro", "second"):
            job = retain(self.processor, event, "Call me Kit.")
            with self.store.connection() as db:
                library.bind(db, self.key, job)
                grants.append(next(s["grant_id"] for s in library.sources(db) if s["id"] == job))
            run = interpret.run(self.store, self.key, interpret.Run(grant=grants[-1], revision=None), tiered=True)
            self.put("Kit", "preferred_name", proposal=run["id"])
        view = self.card()["timeline"]["preferred_name"]
        self.assertEqual(view["summary"], "Kit")
        self.assertEqual(len(view["current"][0]["facts"]), 2)
        for i, grant in enumerate(reversed(grants)):
            with self.store.connection() as db:
                db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))
            card = self.card()
            if not i:
                self.assertEqual(card["timeline"]["preferred_name"]["summary"], "Kit")
                self.assertEqual(len(card["history"]), 1)
            else:
                self.assertNotIn("Kit", json.dumps(card))
                self.assertFalse(card["timeline"])

    def test_long_conditions_arent_cut_into_unconditional_rules(self):
        self.put("Wants feedback " + "only " * 40 + "after asking")
        for i in range(5):
            self.put("Topic " + str(i))
        result = self.card()["timeline"]["interests"]
        self.assertEqual(len(result["current"]), 6)
        self.assertIn("+3 more", result["summary"])
        self.assertNotIn("feedback", result["summary"])

    def test_v7_replacements_are_not_independent_facts(self):
        old = storage.Store(self.store.config.parent/"v7config", self.store.data.parent/"v7data")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:7]):
            old.start()
            with old.connection() as db:
                key = library.ensure(db, self.person)
                for value in ("Books", "Paint"):
                    db.execute("""INSERT INTO changes(card,field,value,author,created)
                                  VALUES(?,'interests',?,'owner','2001-01-01')""", (key, value))
        old.start()
        verify(old)
        with old.connection() as db:
            card = next(c for c in library.snapshot(db)["cards"] if c["id"] == key)
            self.assertEqual(len(card["history"]), 2)
            self.assertEqual(card["timeline"]["interests"]["summary"], "Paint")
            self.assertIsNone(card["entries"]["interests"]["valid_from"])
