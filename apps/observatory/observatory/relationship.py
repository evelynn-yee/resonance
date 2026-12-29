"""Project first-person reports, never prior interpretations, into reviewable views."""
import hashlib
import json
from datetime import date

from .timeline import preview

WINDOW = 14
WINDOWS = ("enduring", "atmosphere")
LENSES = (*WINDOWS, "development", "turning_point")
FIDELITY = """Use the observer's first person. Compare earlier and later experiences by
experienced date, not input order. Neither exaggerate nor dilute the strength
of reported feelings. Strong affection, hurt or indifference can be accurate.
Don't require growth or a tidy resolution. Keep direction of change, uncertainty
and important limits in the hypothesis itself: readers do not see the reason.
A marked event is a candidate, not proof of change. Cite what you rely on."""
PROMPTS = {
    "development": "Trace what changed or stayed steady. Cite at least two days, including the earliest "
                   "and latest supplied. Include a pivotal experience if supported. Do not assume causality.",
    "turning_point": "Describe what this one marked moment meant to me then and why, not a general pattern. "
                     "Cite only [1]. Skip if its significance is unclear. No predictions or enduring verdict.",
    "enduring": "Describe the longer bond suggested by older experiences, not how things feel today.",
    "atmosphere": "Describe only the recent atmosphere, not an enduring trait or a new relationship status.",
}
EXAMPLES = {
    "development": ({"I kept my sketches private.", "I invited them to see a rough draft."},
                    "I went from keeping sketches private to sharing work in progress.",
                    "The invitation came after the earlier reserve."),
    "turning_point": ({"I felt profoundly relieved when they defended my work."},
                      "I felt profound relief when they stood up for my work.",
                      "The report directly describes relief at that moment."),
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
        max(CASE WHEN julianday(substr(created,1,10)) - julianday(experienced) < ? THEN id END),
        max(id) FROM changes WHERE experienced IS NOT NULL GROUP BY card""", (today, WINDOW, WINDOW))
    return {card: dict(enduring=older, atmosphere=recent, development=latest, turning_point=latest)
            for card, older, recent, latest in rows}


def select(key, rows):
    """Choose endpoints first, then marked moments and gaps. Never duplicate a source."""
    ordered = sorted(rows)
    groups, grants, wording = [], set(), set()

    def take(row):
        day, _, field, grant, fact = row
        value = fact["value"].casefold()
        if grant in grants or value in wording or len(groups) == 8:
            return False
        grants.add(grant)
        wording.add(value)
        groups.append(dict(field=field, experienced=day, value=fact["value"],
                           turning_point=fact["turning_point"], tentative=False, facts=[fact]))
        return True

    if key == "turning_point":
        if ordered:
            take(ordered[-1])
    elif key == "development" and ordered:
        take(ordered[0])
        take(ordered[-1])
        for row in reversed(ordered):
            if row[-1]["turning_point"]:
                take(row)
        # Spread remaining slots across time rather than the busiest week.
        while len(groups) < 8:
            days = [date.fromisoformat(g["experienced"]) for g in groups]
            candidates = [r for r in ordered if r[3] not in grants and r[-1]["value"].casefold() not in wording]
            if not candidates:
                break
            take(max(candidates, key=lambda r: min(abs(date.fromisoformat(r[0]) - d) for d in days)))
    else:
        fields = set()
        for first_pass in (True, False):
            for row in reversed(ordered):
                if (not first_pass or row[2] not in fields) and take(row):
                    fields.add(row[2])
    return sorted(groups, key=lambda g: (g["experienced"], g["facts"][0]["id"]))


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
                        pools[key].append((day, fact["id"], field, (source["scope"], source["event_id"]), fact))
    pools["development"] = pools["enduring"] + pools["atmosphere"]
    pools["turning_point"] = [row for row in pools["development"] if row[-1]["turning_point"]]
    if card["kind"] == "soul":
        pools = {k: pools[k] for k in ("development", "turning_point")}
    if blocked:
        blocked.update(("development", "turning_point"))
    card["lenses"] = {}
    for key, rows in pools.items():
        groups = select(key, rows)
        view = card["lenses"][key] = dict(current=groups, summary=preview(groups),
                                         available=len({r[3] for r in rows}), blocked=key in blocked)
        if key in blocked or len(groups) < (1 if key == "turning_point" else 2):
            continue
        if key in ("enduring", "development") and len({g["experienced"] for g in groups}) < 2:
            continue
        # Include even non-selected revisions, but don't invalidate the other window.
        stamp = [card["id"], key, ledger[card["id"]][key], sorted((day, rid) for day, rid, *_ in rows)]
        view["fingerprint"] = hashlib.sha256(json.dumps(stamp).encode()).hexdigest()
