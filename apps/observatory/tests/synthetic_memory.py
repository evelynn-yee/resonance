"""Script the offline model, not the receipt, lineage, or card lifecycle."""
import json
from uuid import uuid4

from observatory import dreaming, learning, memory_store as ms
from test_memory_first import Map


class Notebook:
    def __init__(self, store):
        self.store = store
        self.worker = learning.Worker(store, self, Map())
        self.fields = {}

    def interpret(self, text, perspective):
        return text

    def assess(self, text, interpretation):
        return "review" if self.fields[text] is None else "keep"

    def understand(self, texts, perspective):
        return None  # Never promote a hypothesis to a stated preference.

    def dream(self, kind, items):
        # These scripted statements are unambiguous only if all current
        # interpretations for a field agree. Cite the exact retained wording.
        groups = {}
        for item in items:
            text = item["value"]
            groups.setdefault(self.fields[text], {})[text] = [item["id"]]
        return {field: next(iter(values.items())) for field, values in groups.items() if len(values) == 1}

    def submit(self, text, subject="kit", *, field="preferences", perspective="person", hold=False, replaces=None):
        target = None if hold else field
        if self.fields.setdefault(text, target) != target:
            raise ValueError("Inconsistent script for the same statement")
        event = uuid4().hex
        if not ms.enqueue(self.store, event=event, subject=subject, perspective=perspective,
                          origin="user" if perspective == "person" else "self", scope="synthetic",
                          authorized=True, text=text, replaces=replaces):
            raise AssertionError("Synthetic receipt was not accepted")
        for _ in range(16):
            if not self.worker.step():
                break
        else:
            raise AssertionError("Synthetic worker did not reach idle")
        with self.store.connection() as db:
            state, reason = db.execute("SELECT state,reason FROM experiences WHERE event=?", (event,)).fetchone()
            if reason or state != ("review" if hold else "kept"):
                raise AssertionError((state, reason))
        return event

    def consolidate(self):
        dreaming.consolidate(self.worker)

    def add(self, *args, **kwargs):
        event = self.submit(*args, **kwargs)
        self.consolidate()
        return event

    def withdraw(self, event):
        ms.withdraw(self.store, event)


def reviewed(db, subject, perspective):
    """Only fresh cards citing a kept, verbatim synthetic statement, never raw fallback."""
    cards = ms.active(db, subject, perspective, ("card",))
    if len(cards) != 1:
        return {}
    card, = cards.values()
    data = json.loads(card["body"])
    if data["inputs"] != list(ms.active(db, subject, perspective)):
        return {}  # A newer statement might disagree; wait for the next dream.
    stated = dict(db.execute("""SELECT m.id,m.body FROM supports s JOIN memories m ON s.source=m.id
        JOIN experiences e ON e.event=m.event WHERE s.derived=? AND m.kind='interpretation'
        AND m.state='current' AND e.state='kept' AND e.scope='synthetic' AND m.body=e.source
        AND m.subject=? AND m.perspective=?""", (card["id"], subject, perspective)))
    return {field: value for field, value in data["fields"].items() if value
            and len(refs := data["citations"].get(field, [])) == 1 and stated.get(refs[0]) == value}
