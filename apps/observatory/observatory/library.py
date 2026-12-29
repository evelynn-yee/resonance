"""Owner's card library. No identity resolution or write-through to agents."""
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, model_validator

from .cards import Perspective, _CONDITIONS, _ELIGIBLE, _RECORDS
from .policy import Identifier, Strict
from .processor import Reject, now
from .timeline import Period, consolidate

FIELDS = {
    "soul": ["identity", "designed_role", "observed_patterns", "values", "likes", "dislikes",
             "desires", "curiosities", "aspirations", "convictions", "uncertainties", "history",
             "developing_interests", "intellectual_influences", "open_questions"],
    "person": ["preferred_name", "aliases", "interests", "preferences", "values", "context",
               "observations", "uncertainties"],
    "relationship": ["affection", "trust", "comfort", "admiration", "playfulness", "mutual_influence",
                     "tension", "boundaries", "shared_history", "role", "interaction", "changes", "uncertainties"],
}
Text = Annotated[str, Field(min_length=1, max_length=800, pattern=r"^[^\x00-\x1f\x7f]+$")]
Kind = Literal["soul", "person", "relationship"]


class NewCard(Perspective):
    kind: Kind

    @model_validator(mode="after")
    def direction(self):
        if (self.observer == self.subject) != (self.kind == "soul"):
            raise ValueError("Only a Soul Card can point to self")
        return self


class Edit(Period):
    turning_point: bool = False
    fact: Identifier | None = None
    field: Identifier
    value: Text | None
    previous: int = Field(ge=0)
    proposal: int | None = Field(default=None, gt=0)


def ensure(db, item):
    for subject, kind in ((item.observer, "soul"), (item.subject, item.kind)):
        db.execute("INSERT OR IGNORE INTO library(observer,subject,kind) VALUES(?,?,?)",
                   (item.observer, subject, kind))
    return db.execute("SELECT id FROM library WHERE observer=? AND subject=? AND kind=?",
                      (item.observer, item.subject, item.kind)).fetchone()[0]


def target(db, key):
    row = db.execute("SELECT * FROM library WHERE id=?", (key,)).fetchone()
    if not row:
        raise Reject(404, "Card not found")
    return dict(row)


def bind(db, key, job):
    c = target(db, key)
    row = db.execute("SELECT j.origin " + _ELIGIBLE + " AND j.id=?", (job,)).fetchone()
    if not row or (row[0] == "self") != (c["kind"] == "soul"):
        raise Reject(409, "Choose an eligible self record for Soul or user record for another speaker.")
    if db.execute("SELECT 1 FROM card_sources WHERE job_id=?", (job,)).fetchone():
        raise Reject(409, "Already assigned. Withdraw the existing grant first.")
    db.execute("INSERT INTO card_sources(job_id,observer,subject) VALUES(?,?,?)",
               (job, c["observer"], c["subject"]))


def sources(db):
    return [dict(r) for r in db.execute(
        "SELECT j.id,j.scope,j.event_id,j.origin,r.evidence,s.* "
        + _RECORDS + "LEFT JOIN card_sources s ON s.job_id=j.id " + _CONDITIONS
        + " ORDER BY r.seq DESC")]


def source(db, c, grant):
    row = db.execute("SELECT r.evidence " + _ELIGIBLE + """
        AND j.id IN (SELECT job_id FROM card_sources WHERE observer=? AND subject=? AND grant_id=?
                     AND (destination IS NULL OR destination=?))
        """, (c["observer"], c["subject"], grant, c["id"])).fetchone()
    if not row:
        raise Reject(409, "Source is no longer available for this perspective.")
    return row[0]


def edit(db, key, item, *, agent=None):
    """Agent identity, when present, must come from trusted host code, never HTTP."""
    c = target(db, key)
    if agent is not None and agent != c["observer"]:
        raise Reject(403, "Wrong steward")
    if item.field not in FIELDS[c["kind"]]:
        raise Reject(422, "Invalid field for this card")
    if item.turning_point and (not item.value or c["kind"] not in ("relationship", "soul")
                               or not db.execute("SELECT 1 FROM steward").fetchone()):
        raise Reject(422, "Only a space self or relationship report can be marked.")
    # A field version protects the entire list a reviewer saw. Never fall
    # back to an older revision of the same fact when a grant disappears.
    heads = {}
    for row in db.execute("SELECT * FROM changes WHERE card=? AND field=? ORDER BY id DESC",
                          (key, item.field)):
        heads.setdefault(row["fact"], row)
    visible = {}
    for fact, row in heads.items():
        if row["reading"]:
            grant = db.execute("SELECT grant_id FROM readings WHERE id=?", (row["reading"],)).fetchone()[0]
            try:
                source(db, c, grant)
            except Reject:
                continue
        visible[fact] = row
    latest = next(iter(visible.values()), None)
    if item.previous != (latest["id"] if latest else 0):
        raise Reject(409, "Field changed. Refresh and review the latest version.")
    fact = item.fact
    if "fact" not in item.model_fields_set and not item.proposal:
        # Legacy single-value clients cannot safely choose between multiple facts.
        active = [k for k, row in visible.items() if row["value"] is not None]
        if len(active) > 1:
            raise Reject(409, "Choose a specific fact.")
        fact = active[0] if active else None
    last = visible.get(fact)
    if fact and (not last or last["value"] is None or item.proposal):
        raise Reject(409, "Choose an available fact or add a separate proposal.")
    if not fact and item.value is None:
        raise Reject(409, "Choose a fact to clear.")
    reading = last["reading"] if last else None
    if item.proposal is not None:
        row = pending(db, key, item.proposal)
        # Independent owner quotes still require the field version the reviewer just saw.
        stale = row["model"] != "owner quote" and latest and latest["created"] > row["started"]
        if row["field"] != item.field or not item.value or stale:
            raise Reject(409, "Mismatched or outdated suggestion. Dismiss and run again.")
        reading = item.proposal
        state = "accepted" if item.value == row["value"] else "revised"
        db.execute("UPDATE readings SET state=?,reviewed=? WHERE id=?", (state, now(), reading))
    stamp = now()
    period = [getattr(item, k) if k in item.model_fields_set or not last else last[k]
              for k in ("valid_from", "valid_until", "disputed")]
    if period[0] and period[1] and period[0] > period[1]:
        raise Reject(422, "End precedes start.")
    mark = item.turning_point
    if last and item.value and "turning_point" not in item.model_fields_set:
        mark = last["turning_point"]
    db.execute("""INSERT INTO changes(card,field,value,author,created,reading,fact,recorded,
                  valid_from,valid_until,disputed,turning_point) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
               (key, item.field, item.value, "agent" if agent else "owner", stamp, reading,
                fact or uuid4().hex, last["recorded"] if last else stamp, *period, mark))


def pending(db, key, rid, *, dismiss=False):
    row = db.execute("SELECT * FROM readings WHERE id=? AND card=?", (rid, key)).fetchone()
    allowed = ("pending", "human") if dismiss else ("pending",)
    if not row or row["state"] not in allowed:
        raise Reject(409, "Not an open suggestion")
    source(db, target(db, key), row["grant_id"])
    return row


def incorporate(db, card, rid):
    """Apply a source once, under the existing field version and withdrawal checks."""
    key = card['id']
    row = pending(db, key, rid)
    field, basis, value = row['field'], row['basis'], row['value']
    if basis not in ('stated', 'inferred') or field in ('boundaries', 'uncertainties', 'aliases', 'designed_role'):
        return 'pending'
    if basis == 'stated' and value != source(db, card, row['grant_id']):
        return 'pending'  # A shorter quote can omit a condition.
    if db.execute("""SELECT 1 FROM readings WHERE card=? AND grant_id=? AND field=?
                     AND state IN ('accepted','revised')""", (key, row['grant_id'], field)).fetchone():
        return 'pending'
    current = next(c for c in snapshot(db)['cards'] if c['id'] == key)
    view = current['timeline'].get(field)
    if view and (view['disputed'] or view['upcoming'] or
                 (field in ('preferred_name', 'preferences', 'interaction', 'identity', 'role') and
                  any(g['value'] != value for g in view['current']))):
        return 'pending'
    if any(h['field'] == field and h['created'] > row['started'] for h in current['history']):
        return 'pending'
    edit(db, key, Edit(proposal=rid, field=field, value=value, previous=current['versions'].get(field, 0)),
         agent=card['observer'])
    return 'accepted'


def snapshot(db):
    cards = {r["id"]: dict(r, history=[], versions={}, entries={}, timeline={})
             for r in db.execute("SELECT * FROM library ORDER BY id")}
    evidence = sources(db)
    grants = {s["grant_id"]: s for s in evidence if s["grant_id"]}
    runs = {}
    for row in db.execute("SELECT * FROM readings ORDER BY id DESC"):
        run = dict(row)
        if run["grant_id"] not in grants:
            run.update(state="unavailable", route=None, field=None, value=None, basis=None, reason=None)
        else:
            original = grants[run['grant_id']]
            run['event'] = (original['scope'], original['event_id'])
            name = run['field'] == 'preferred_name' and original['evidence'] == f"Call me {run['value']}."
            if run['basis'] == 'stated' and run['value'] != original['evidence'] and not name:
                run['basis'] = 'inferred'  # a shortened or rewritten proposal is not a direct report
        runs[row["id"]] = run
    today = now()[:10]
    seen = set()
    for row in db.execute("SELECT * FROM changes ORDER BY id DESC"):
        card = cards[row["card"]]
        field = row["field"]
        key = row["card"], field, row["fact"]
        latest = key not in seen
        seen.add(key)
        if row["reading"] and runs[row["reading"]]["state"] == "unavailable":
            continue
        change = dict(row, turning_point=bool(row["turning_point"]), disputed=bool(row["disputed"]))
        if row['reading']:
            run = runs[row['reading']]
            change['event'] = run['event']
            change['basis'] = ('correction' if run['basis'] == 'stated' and row['value'] != run['value']
                               else run['basis'])
        card["history"].append(change)
        if latest:
            card["versions"].setdefault(field, row["id"])
            if row["value"] is not None:
                card["timeline"].setdefault(field, []).append(change)
    for card in cards.values():
        for field, rows in card["timeline"].items():
            view = consolidate(field, rows, today, runs)
            card["timeline"][field] = view
            # Compatibility projection: never imply one fact wins over others.
            if len(rows) == 1 and view["current"]:
                card["entries"][field] = rows[0]
    return dict(cards=list(cards.values()), runs=list(runs.values()), sources=evidence,
                fields=FIELDS, today=today)
