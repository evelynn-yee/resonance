"""Project first-person reports, never prior interpretations, into two review scopes."""
import hashlib
import json
from datetime import date

from .timeline import preview

WINDOW = 14
LENSES = ("enduring", "atmosphere")
PROMPTS = {
    "enduring": "Describe the longer bond suggested by older experiences, not how things feel today.",
    "atmosphere": "Describe only the recent atmosphere, not an enduring trait or a new relationship status.",
}
EXAMPLES = {
    "enduring": ({"I felt safe admitting a mistake.", "I could disagree without fear."},
                 "I may trust them enough to be candid.",
                 "Both admitting a mistake and disagreeing involved taking an interpersonal risk."),
    "atmosphere": ({"I felt tense after our argument.", "I was relieved when we spoke again."},
                   "I may be relaxing again after a difficult exchange.",
                   "The relief suggests some easing of tension, not proof of a resolution."),
}


def revisions(db, today):
    # Include withdrawn and cleared revisions. A challenge once considered must
    # not disappear and quietly reinstate a prior interpretation. Recent changes
    # count in the recent ledger even after aging into the older pool.
    rows = db.execute("""SELECT card,
        max(CASE WHEN julianday(?) - julianday(experienced) >= ? THEN id END),
        max(CASE WHEN julianday(substr(created,1,10)) - julianday(experienced) < ? THEN id END)
        FROM changes WHERE experienced IS NOT NULL GROUP BY card""", (today, WINDOW, WINDOW))
    return {card: dict(enduring=older, atmosphere=recent) for card, older, recent in rows}


def attach(card, today, runs, sources, ledger):
    """Use immutable experience dates; a correction today isn't a new interaction."""
    pools = {key: [] for key in LENSES}
    blocked = set()
    for field, view in card["timeline"].items():
        for state in ("current", "disputed"):
            for group in view[state]:
                for fact in group["facts"]:
                    run = runs.get(fact["reading"])
                    source = sources.get(run["grant_id"]) if run else None
                    if not source or source["destination"] != card["id"] or source["origin"] != "self":
                        continue
                    day = source["experienced"]
                    age = (date.fromisoformat(today) - date.fromisoformat(day)).days
                    if age < 0:
                        continue
                    key = "atmosphere" if age < WINDOW else "enduring"
                    if state == "disputed":
                        blocked.add(key)
                    elif run["basis"] in ("stated", "observed"):
                        pools[key].append((day, fact["id"], field, run["grant_id"], fact))
    card["lenses"] = {}
    for key, rows in pools.items():
        # Show at most eight distinct reports; prefer breadth across dimensions.
        groups, fields, grants, wording = [], set(), set(), set()
        for first_pass in (True, False):
            for day, _, field, grant, fact in sorted(rows, reverse=True):
                value = fact["value"].casefold()
                if (first_pass and field in fields) or grant in grants or value in wording or len(groups) == 8:
                    continue
                fields.add(field)
                grants.add(grant)
                wording.add(value)
                groups.append(dict(field=field, experienced=day, value=fact["value"],
                                   tentative=False, facts=[fact]))
        view = card["lenses"][key] = dict(current=groups, summary=preview(groups),
                                         available=len(rows), blocked=key in blocked)
        if key in blocked or len(groups) < 2:
            continue
        if key == "enduring" and len({g["experienced"] for g in groups}) < 2:
            continue
        # Include even non-selected revisions, but don't invalidate the other window.
        stamp = [card["id"], key, ledger[card["id"]][key], sorted((day, rid) for day, rid, *_ in rows)]
        view["fingerprint"] = hashlib.sha256(json.dumps(stamp).encode()).hexdigest()
