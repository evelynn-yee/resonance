"""Offline, single-scope episode rehearsal. No model, store or connector."""
from collections import Counter
import re

from test_connector_rehearsal import Turn, group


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
