"""Synthetic, directional person cards. Only trusted fixture code assigns sources."""
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from .policy import Identifier, Strict
from .storage import Store


class Perspective(Strict):
    observer: Identifier
    subject: Identifier


@dataclass(frozen=True)
class Entry:
    field: str
    value: str
    basis: Literal["stated", "inferred"]
    status: Literal["reported", "tentative", "disputed"]
    sources: tuple[str, ...]


# Only retained, direct fixture observations. No review queue, nested reflections,
# protected material, or automatic inheritance from a corrected record.
_RECORDS = " FROM records r JOIN jobs j ON j.id=r.job_id "
_CONDITIONS = """
    WHERE j.scope='synthetic' AND j.state='done' AND j.decision='KEEP'
      AND j.origin IN ('user','self') AND r.superseded_by IS NULL
      AND r.protected=0 AND r.seed=0
      AND NOT EXISTS (SELECT 1 FROM links WHERE job_id=j.id AND relation='parent')
"""
_ELIGIBLE = _RECORDS + _CONDITIONS


def assign(store: Store, pair: Perspective, job_id: str) -> None:
    """The fixture attests that subject spoke to observer. Not an agent tool."""
    if pair.observer == pair.subject:
        raise ValueError("Expected two distinct participants")
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        source = db.execute("SELECT 1 " + _ELIGIBLE + " AND j.id=?", (job_id,)).fetchone()
        if not source:
            raise ValueError("Ineligible source")
        previous = db.execute("SELECT observer,subject FROM card_sources WHERE job_id=?",
                              (job_id,)).fetchone()
        if previous:
            if tuple(previous) != (pair.observer, pair.subject):
                raise ValueError("Source already assigned")
            return
        db.execute("INSERT INTO card_sources(job_id,observer,subject) VALUES(?,?,?)",
                   (job_id, pair.observer, pair.subject))


def withdraw(store: Store, pair: Perspective, job_id: str) -> None:
    """Withdraw card use only. Retention of the observation is separate."""
    with store.connection() as db:
        db.execute("DELETE FROM card_sources WHERE job_id=? AND observer=? AND subject=?",
                   (job_id, pair.observer, pair.subject))


def card(store: Store, pair: Perspective) -> list[Entry]:
    """Rebuild from current sources in one snapshot; never use a card as evidence."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT j.id,j.event_id,r.evidence " + _ELIGIBLE + """
              AND j.id IN (SELECT job_id FROM card_sources WHERE observer=? AND subject=?)
              ORDER BY r.seq""", (pair.observer, pair.subject)).fetchall()
    return _interpret(rows)


def _interpret(rows) -> list[Entry]:
    # A deliberately tiny fixture language, not a general natural-language parser.
    stated = defaultdict(lambda: defaultdict(list))
    requests = {}
    for job, event, text in rows:
        name = re.fullmatch(r"Call me ([A-Za-z][A-Za-z'-]{0,39})[.]", text)
        if name:
            stated["preferred_name"][name[1]].append(job)
        elif text == "You are my mentor.":
            stated["observer_is_mentor"]["yes"].append(job)
        elif text == "You are not my mentor.":
            stated["observer_is_mentor"]["no"].append(job)
        elif text in ("Could you review my sketch?", "Could you review my draft?"):
            requests.setdefault(event, job)

    entries = []
    for field, values in stated.items():
        status = "disputed" if len(values) > 1 else "reported"
        for value, sources in values.items():
            entries.append(Entry(field, value, "stated", status, tuple(sources)))
    if len(requests) >= 2:
        entries.append(Entry("interaction", "May seek feedback from this observer",
                             "inferred", "tentative", tuple(requests.values())))
    return entries
