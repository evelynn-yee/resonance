"""Offline, single-scope episode rehearsal. No model, store or connector."""
from collections import Counter
from dataclasses import dataclass
import re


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


def episode(messages):
    """Group references, then resolve them against the unchanged source text."""
    sources = dict(messages)
    if len(sources) != len(messages):
        raise ValueError("expected unique source IDs within a case")
    (bucket,) = group(Turn(source) for source in sources).values()
    return [(source, sources[source]) for source in bucket["sources"]]


CUE = re.compile(r"\b(?:i meant|i feel|i (?:don't )?trust you|only when)\b", re.I)


def detect(text):
    return bool(CUE.search(text))


def score(original, retained, expected):
    """Count source IDs within one case. Missing inputs count as end-to-end misses."""
    flagged = {source for source, text in retained if detect(text)}
    exact = {source for source, text in set(original).intersection(retained)}
    return Counter(exact=len(exact), targets=len(exact & expected),
                   hits=len(flagged & expected), misses=len(expected - flagged),
                   false_positives=len(flagged - expected))
