"""Use the real sibling exporter if available, with an invented data store."""

import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from forge import protocol
from forge.protocol import encode, inspect_bundle, sha

DISTILLERY = Path(__file__).resolve().parents[2] / "distillery"


class Demo:
    personal = ()

    def __init__(self):
        self.edits = {}
        self.bundle = None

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
        } | self.edits.get((kind, i), {})

    def put(self, k, obj):
        self.bundle = obj


def unchecked_zip(repo, ids):
    """Construct an untrusted, checksummed ZIP from the same inputs, bypassing export."""
    files = {name: b"" for name in protocol.FILES}
    rows = []
    for i in ids:
        example = repo.get("example", i)
        split = repo.get("source", i)["split"]
        messages = [
            {"role": role, "content": example[role]} for role in ("user", "assistant")
        ]
        files[split + ".jsonl"] += encode({"messages": messages}) + b"\n"
        refs = []
        for u in example["units"]:
            source = repo.get("source", repo.get("unit", u)["source"])
            refs.append({"source": source["id"], "digest": source["sha256"]})
        rows.append({"example": i, "split": split, "refs": refs})
    checks = {k: sha(v) for k, v in files.items()}
    files["lineage.local.json"] = encode(dict(synthetic=True, rows=rows, checksums=checks))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buf.getvalue()


@unittest.skipUnless(
    (DISTILLERY / "distillery/workshop.py").exists(), "Sibling Distillery not present"
)
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, "path", [str(DISTILLERY), *sys.path]):
            from distillery import workshop

        cls.workshop = workshop

    def test_distillery(self):
        r = Demo()
        for personal in ((), ("a",), ("b",), ("a", "b")):
            r.personal = personal
            data = self.workshop.bundle(r, ["a", "b"])
            dataset, files = inspect_bundle(data)
            self.assertEqual(dataset["id"], r.bundle["id"])
            self.assertIs(dataset["synthetic"], not personal)
            self.assertIs(r.bundle["synthetic"], not personal)
            self.assertEqual(set(files), {"train.jsonl", "eval.jsonl"})

    def test_rejections_on_both_sides(self):
        pair = ["a", "b"]
        # Verify the unchecked writer itself is accepted before varying one condition.
        inspect_bundle(unchecked_zip(Demo(), pair))
        cases = [
            (["b"], {}, "training"),
            (["a", "a"], {}, "Repeated"),
            (
                pair,
                {
                    ("example", "a"): {"user": "Straße light"},
                    ("example", "b"): {"user": " STRASSE\t  LIGHT "},
                },
                "Repeated",
            ),
            (pair, {("example", "b"): {"units": []}}, "missing source"),
            (pair, {("source", "b"): {"id": "a"}}, "Source leakage"),
            (pair, {("source", "b"): {"sha256": "a"}}, "Source leakage"),
            (pair, {("source", "b"): {"sha256": ""}}, "Source leakage"),
        ]
        for role in ("user", "assistant"):
            for text in ("\t ", None, "x" * 32001):
                edits = {("example", "b"): {role: text}}
                cases.append((pair, edits, "Invalid role or content"))
            for token in ("<|", "|>", "<think>", "</think>"):
                edits = {("example", "b"): {role: "a" + token + "b"}}
                cases.append((pair, edits, "control tokens"))
        for index, (ids, edits, reason) in enumerate(cases):
            with self.subTest(index=index, reason=reason):
                r = Demo()
                r.edits = edits
                with self.assertRaises(self.workshop.Invalid):
                    self.workshop.bundle(r, ids)
                self.assertIsNone(r.bundle)
                with self.assertRaisesRegex(ValueError, reason):
                    inspect_bundle(unchecked_zip(r, ids))

    def test_row_count_limits(self):
        r = Demo()
        ids = [str(n) for n in range(501)]
        for i in ids:
            r.edits["example", i] = {"user": "Q" + i, "assistant": "A" + i}
        for selection in ([], ids):
            with self.assertRaisesRegex(self.workshop.Invalid, "1–500"):
                self.workshop.bundle(r, selection)
            self.assertIsNone(r.bundle)
            with self.assertRaisesRegex(ValueError, "1–500"):
                inspect_bundle(unchecked_zip(r, selection))
        dataset, _ = inspect_bundle(self.workshop.bundle(r, ids[:500]))
        self.assertEqual(dataset["train"], 500)

    def test_train_only_preserves_unicode_and_message_limit(self):
        r = Demo()
        edit = {"user": "One\x85two\u2028three\u2029four", "assistant": "🌙" * 32000}
        r.edits["example", "a"] = edit
        dataset, files = inspect_bundle(self.workshop.bundle(r, ["a"]))
        self.assertEqual((dataset["train"], dataset["eval"]), (1, 0))
        self.assertEqual(dataset["id"], r.bundle["id"])
        self.assertEqual(files["eval.jsonl"], b"")
        (messages,) = protocol.rows(files["train.jsonl"])
        self.assertEqual({m["role"]: m["content"] for m in messages}, edit)

    def test_byte_limits_include_lineage_and_zip_overhead(self):
        self.assertEqual(self.workshop.MAX_ZIP, protocol.MAX_ZIP)
        self.assertEqual(protocol.MAX_ZIP, 16 * 1024**2)
        r = Demo()
        r.edits["example", "a"] = {"assistant": "🌙" * 1000}
        raw = self.workshop.bundle(r, ["a"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            size = sum(item.file_size for item in archive.infolist())
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as compressed:
                for name in archive.namelist():
                    compressed.writestr(name, archive.read(name))
        self.assertLess(len(buf.getvalue()), size - 1)
        with (
            patch.object(self.workshop, "MAX_ZIP", len(raw)),
            patch.object(protocol, "MAX_ZIP", len(raw)),
        ):
            inspect_bundle(self.workshop.bundle(r, ["a"]))
        for limit, reason, data in (
            (size - 1, "Dataset", buf.getvalue()),
            (len(raw) - 1, "ZIP", raw),
        ):
            with (
                self.subTest(limit=limit),
                patch.object(self.workshop, "MAX_ZIP", limit),
                patch.object(protocol, "MAX_ZIP", limit),
            ):
                r.bundle = None
                with self.assertRaisesRegex(self.workshop.Invalid, reason):
                    self.workshop.bundle(r, ["a"])
                self.assertIsNone(r.bundle)
                with self.assertRaises(ValueError):
                    inspect_bundle(data)
