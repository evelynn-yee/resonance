"""Offline episode experiment. No inference, capture service or persistent session state."""
import unittest
from dataclasses import dataclass, replace

from connector_rehearsal import snapshots


@dataclass(frozen=True)
class Turn:
    source: str
    agent: str = "rook"
    participant: str = "kit"
    session: str = "studio"
    window: str = "first-opt-in"
    task: str = "repair"
    correction: bool = False
    delivered: bool = True
    contribute: bool = True


def group(turns):
    """Use supplied task and correction labels, never infer a topic from message count."""
    accepted = {}
    for turn in turns:
        source = turn.agent, turn.participant, turn.session, turn.source
        if source in accepted and accepted[source] != turn:
            raise ValueError("conflicting replay")
        accepted[source] = turn
    episodes = {}
    for turn in accepted.values():
        if not turn.delivered or not turn.contribute:
            continue
        key = (turn.agent, turn.participant, turn.session, turn.window, turn.task)
        episode = episodes.setdefault(key, {"sources": [], "review": []})
        episode["sources"].append(turn.source)
        if turn.correction:
            episode["review"].append(turn.source)
    return episodes


class Connector(unittest.TestCase):
    def test_review_correction_withdrawal(self):
        common = {"soul": "Paper gears", "relationship": "Keep sketches private"}
        self.assertEqual(list(snapshots()), [
            {}, dict(common, person="One question"), dict(common, person="Two options"), common])

    def test_one_task_one_experience_with_a_correction_inside(self):
        turns = [Turn(str(i)) for i in range(100)]
        turns.insert(50, Turn("switch", correction=True))
        episodes = group(turns + turns)
        self.assertEqual(len(episodes), 1)
        only = next(iter(episodes.values()))
        self.assertEqual(len(only["sources"]), 101)
        self.assertEqual(only["review"], ["switch"])

    def test_no_backfill_cross_scope_or_failed_turn(self):
        a = Turn("before")
        turns = [a, Turn("paused", contribute=False), Turn("failed", delivered=False),
                 Turn("after", window="second-opt-in"), replace(a, agent="owl"),
                 replace(a, participant="fern"), replace(a, session="garden"),
                 Turn("personal", task="friendship")]
        episodes = group(turns)
        self.assertEqual(len(episodes), 6)
        self.assertEqual(sorted(row["sources"][0] for row in episodes.values()),
                         ["after", "before", "before", "before", "before", "personal"])
        self.assertTrue(all(len(row["sources"]) == 1 for row in episodes.values()))

    def test_relabelled_retry_cannot_reopen_a_paused_turn(self):
        with self.assertRaises(ValueError):
            group([Turn("same", contribute=False), Turn("same", window="second-opt-in")])
