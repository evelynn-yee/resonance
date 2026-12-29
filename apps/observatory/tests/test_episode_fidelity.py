"""Invented workshop messages; the answer key is used only for scoring."""
from collections import Counter
import unittest

from episode_fidelity import episode, score


def workshop(inserts):
    steps = iter(f"Checked the fit of panel {n}." for n in range(1, 102))
    return [(f"s{i}", inserts[i] if i in inserts else next(steps)) for i in range(1, 102)]


def cases():
    for name, text in {
        "correction": "I meant written instructions, not a demonstration. Please switch back.",
        "disclosure": "I feel ashamed that I still need help reading the plans.",
        "relationship": "I used to check every joint you made. Now I leave the whole frame to you.",
        "condition": "Offer advice only when I ask for it, unless someone could get hurt.",
    }.items():
        for position, key in [(1, "s1"), (51, "s51"), (101, "s101")]:
            yield name, workshop({position: text}), {key}
    yield "progression", workshop({
        1: "I don't trust you to check the plans alone yet.",
        51: "Today I let you check them alone, but I still waited by the door.",
        101: "I trust you to check the plans alone now, except for the load calculations.",
    }), {"s1", "s51", "s101"}
    yield "mundane", workshop({}), set()
    yield "decoys", workshop({
        1: "I feel a burr along the left edge.",
        51: 'The sample engraving reads “I trust you”.',
        101: "The gauge moves only when the clamp is tight.",
    }), set()


class EpisodeFidelity(unittest.TestCase):
    def test_source_collision_cannot_overwrite_text(self):
        with self.assertRaises(ValueError):
            episode([("s1", "Keep the drawing."), ("s1", "Discard the drawing.")])

    def test_exact_replay_including_order_and_qualifiers(self):
        for name, messages, expected in cases():
            with self.subTest(case=name, targets=expected):
                self.assertEqual(len(messages), 101)
                self.assertEqual(episode(messages), messages)

    def test_full_episode_and_last_ten(self):
        full, tail = Counter(), Counter()
        for name, messages, expected in cases():
            retained = episode(messages)
            result = score(messages, retained, expected)
            full.update(result)
            tail.update(score(messages, messages[-10:], expected))
            with self.subTest(case=name, targets=expected):
                self.assertEqual(result["misses"], int(name in ("relationship", "progression")))
                self.assertEqual(result["false_positives"], 3 if name == "decoys" else 0)
        self.assertEqual(full, Counter(exact=1515, targets=15, hits=11, misses=4, false_positives=3))
        self.assertEqual(tail, Counter(exact=150, targets=5, hits=4, misses=11, false_positives=1))

    def test_same_id_without_exception_is_not_exact(self):
        original = [("s1", "Offer advice only when I ask, except during a fire.")]
        shortened = [("s1", "Offer advice only when I ask.")]
        self.assertEqual(score(original, shortened, {"s1"})["targets"], 0)
