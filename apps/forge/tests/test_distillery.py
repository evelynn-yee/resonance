"""Use the real sibling exporter if available, with an invented data store."""

import sys
import unittest
from pathlib import Path

from forge.protocol import inspect_bundle


class Demo:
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
        data = bundle(r, ["a", "b"])
        self.assertEqual(inspect_bundle(data)[0]["id"], r.bundle["id"])
