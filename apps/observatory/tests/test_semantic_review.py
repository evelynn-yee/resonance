"""Checks the evaluation, not the ability of a live model."""
import json
import unittest

from semantic_review import baseline, evaluate, packet, render, unique


class SemanticReview(unittest.TestCase):
    def test_blinding_and_reference_counts(self):
        for kind, size, counts in [
                ("workshop", 15, dict(hits=11, misses=4, false_positives=3, exact=10)),
                ("pairs", 12, dict(hits=0, misses=6, false_positives=2, exact=6))]:
            rows = packet(kind)
            self.assertEqual(len(rows), size)
            hidden = {k: (messages, set()) for k, (messages, _) in rows.items()}
            self.assertEqual(render(rows), render(hidden))
            self.assertEqual(evaluate(rows, baseline(rows))["counts"], counts)

    def test_separated_pairs(self):
        def targets(kind):
            rows = packet(kind)
            result = {messages[-1][1]: bool(expected) for messages, expected in rows.values()}
            self.assertEqual(len(result), len(rows))
            self.assertEqual(sum(result.values()), 3)
            return result

        a, b = targets("split-a"), targets("split-b")
        self.assertEqual(a, {line: not value for line, value in b.items()})
        joined = [messages for kind in ("split-a", "split-b") for messages, _ in packet(kind).values()]
        self.assertCountEqual(joined, [messages for messages, _ in packet("pairs").values()])

    def test_invalid_output_is_not_abstention(self):
        rows = packet("workshop")
        answers = {label: sorted(key) for label, (_, key) in rows.items()}
        self.assertFalse(evaluate(rows, answers)["errors"])
        for bad in [{}, {**answers, "X": []}, *({**answers, "E01": value}
                    for value in (["s102"], ["s1", "s1"], "s1", [1], None))]:
            with self.assertRaises(ValueError):
                evaluate(rows, bad)
        with self.assertRaises(ValueError):
            json.loads('{"E01": [], "E01": ["s1"]}', object_pairs_hook=unique)
