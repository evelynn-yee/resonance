"""Use the real sibling exporter if available, with an invented data store."""

import sys
import unittest
from pathlib import Path

from forge.protocol import inspect_bundle


class Demo:
    personal = ()
    def get(self, kind, i):
        return {
            "id": i,
            "decision": "Approved",
            "parent": i,
            "units": [i],
            "generation": i,
            "state": "done",
            "rev": i,
            "source": i,
            "withdrawn": False,
            "export": True,
            "synthetic": i not in self.personal,
            "voice": "Mira",
            "split": "eval" if i == "b" else "train",
            "family": i,
            "sha256": i,
            "user": "Hi" if i == "a" else "Can I fix the lamp?",
            "assistant": "Hello!" if i == "a" else "Check the bulb.",
        }

    def put(self, k, obj):
        self.bundle = obj


class Integration(unittest.TestCase):
    @unittest.skipUnless(
        Path("../distillery/distillery/workshop.py").exists(),
        "Sibling Distillery not present",
    )
    def test_distillery(self):
        sys.path.insert(0, str(Path("../distillery").resolve()))
        from distillery.workshop import bundle

        r = Demo()
        for personal in ((), ("a",), ("b",), ("a", "b")):
            r.personal = personal
            data = bundle(r, ["a", "b"])
            dataset, files = inspect_bundle(data)
            self.assertEqual(dataset["id"], r.bundle["id"])
            self.assertIs(dataset["synthetic"], not personal)
            self.assertIs(r.bundle["synthetic"], not personal)
            self.assertEqual(set(files), {"train.jsonl", "eval.jsonl"})
