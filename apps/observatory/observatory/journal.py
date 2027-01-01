"""Candidate handling only. A journal is neither evidence nor a second store."""
import json
import re

from . import memory_models as mm, verify
from .memory_text import GRANT, WITHDRAWAL


def recover(db, subject, view, items):
    """Return untrusted notes for fresh original + omission review, never a prior card.

    `items` is the current interpretation snapshot keyed by memory ID. Do not
    search backwards for a *matching* journal: the latest revision is a fence,
    even if it is classic, empty or contains no surviving notes.
    """
    latest = db.execute("""SELECT id,state,body FROM memories
        WHERE subject=? AND perspective=? AND kind='card' ORDER BY id DESC LIMIT 1""",
        (subject, view)).fetchone()
    if not latest or latest['state'] != 'retired' or db.execute("""SELECT 1 FROM memories
            WHERE subject=? AND perspective=? AND kind='card' AND state='current'""",
            (subject, view)).fetchone():
        return []
    body = json.loads(latest['body'])
    if 'journal' not in body:
        return []

    # Check actual support edges, not just the IDs declared by the old JSON.
    # No raw receipts, retired interpretations or card fields become evidence.
    sources, surviving = set(), set()
    withdrawn = False
    for key, state, receipt in db.execute("""SELECT m.id,m.state,e.state FROM supports s
            LEFT JOIN memories m ON m.id=s.source AND m.kind='interpretation'
                AND m.subject=? AND m.perspective=?
            LEFT JOIN experiences e ON e.event=m.event AND e.subject=m.subject AND e.perspective=m.perspective
            WHERE s.derived=?""", (subject, view, latest['id'])):
        if receipt is None:
            raise RuntimeError('Invalid retired journal scope')
        sources.add(key)
        if state == 'retired' and receipt == 'withdrawn':
            withdrawn = True
        if state == 'current' and receipt == 'kept' and key in items:
            surviving.add(key)
    verify._hybrid_card(body, 'soul' if view == 'self' else view, sources)
    if not withdrawn:
        return []
    return [note for note in body['journal'] if surviving.issuperset(note['citations'])]


EQUIVALENT = """Identify only strict paraphrases among these journal entries. Return pairs of
earlier and later entry numbers only when each states EVERYTHING in the other and nothing more.
Preserve different actors, actions, initiative, incidents, tense, objects, details, reasons,
degree, uncertainty, questions, changes, conditions, exceptions and negation. A shared topic
or partial overlap is NOT equivalence. If unsure leave both distinct. Each later entry can
appear at most once. Return duplicates: [] if none. Never rewrite or combine entries."""

# Keep the comparison surface narrow. English backstops, not a semantic test.
# No questions, quotations, contractions, numerals or compound punctuation.
_PLAIN = re.compile(r'(I|We|They|He|She|The human|The assistant) [A-Za-z ]+\.?')
_QUALIFIED = re.compile(
    r'\b(?:no|not|none|neither|nor|never|nothing|nobody|without|cannot|avoid\w*|refus\w*|'
    r'dislik\w*|hate\w*|reject\w*|stop\w*|instead|rather|except\w*|unless|only|if|when\w*|while|but|yet|'
    r'although|though|despite|however|until|since|before|after\w*|then|now|later|once|'
    r'previous\w*|formerly|used to|still|again|recent\w*|chang\w*|switch\w*|start\w*|'
    r'today|tonight|yesterday|tomorrow|during|temporar\w*|permanent\w*|'
    r'always|sometimes|often|rarely|usually|every\w*|all|some|more|less|most|least|'
    r'may|might|must|could|would|should|perhaps|maybe|seem\w*|wonder\w*|unsure|'
    r'and|or|one|two|three|four|five|six|seven|eight|nine|ten)\b', re.I)


def _duplicates(model, batch, checkpoint):
    words = {item['number']: set(item['text'].casefold().rstrip('.').split()) for item in batch}
    ids = list(words)
    number = dict(type='integer', enum=ids)
    pair = mm._object(earlier=number, later=number)
    schema = mm._object(duplicates=dict(type='array', items=pair, maxItems=len(ids)-1))
    result = model._call(model.organizer, EQUIVALENT, dict(entries=batch), schema, checkpoint)
    links = {}
    for link in result['duplicates']:
        a, b = link['earlier'], link['later']
        if (type(a) is not int or type(b) is not int or a not in ids or b not in ids
                or a >= b or b in links):
            raise ValueError('Invalid journal equivalence')
        links[b] = a
    # A=B, B=C does not justify hiding C behind A. Keep the direct witness.
    hidden = set()
    for b in sorted(links):
        a = links[b]
        # Literal additions ("tea" / "hot tea") and reordered words can
        # change meaning. Exact normalized repeats are handled at intake.
        if a not in hidden and not (words[a] <= words[b] or words[b] <= words[a]):
            hidden.add(b)
    return hidden


def distinct(entries, model, checkpoint):
    """Return (one-based original number, intact note) pairs for organizing only."""
    numbered = list(enumerate(entries, 1))
    groups = {}
    for number, note in numbered:
        text = note['value']
        match = _PLAIN.fullmatch(text)
        if not match or _QUALIFIED.search(text) or GRANT.search(text) or WITHDRAWAL.search(text):
            continue
        # Independent occasions, a different voice or a different epistemic
        # status are never interchangeable, even for word-for-word repeats.
        key = frozenset(note['citations']), note['verdict'], match[1]
        groups.setdefault(key, []).append(dict(number=number, text=text))
    hidden = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        budget = model._budget(EQUIVALENT, model.organizer) - mm._size(dict(entries=[]))
        for batch in mm._batches(group, budget):
            if len(batch) > 1:
                hidden.update(_duplicates(model, batch, checkpoint))
    return [(i, note) for i, note in numbered if i not in hidden]
