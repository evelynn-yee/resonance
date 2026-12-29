"""One local lookup per eligible request. No transcript store, directory export or writeback."""
import os
import re
import secrets
import time
import unicodedata
from pathlib import Path

from pydantic import Field, ValidationError

from . import current_cards, identities, library, spaces
from .handoff import millis
from .private_reader import private_reader
from .storage import Store


class Query(identities.Conversation):
    cue: str = Field(max_length=2000)


class UnifiedQuery(Query):
    mentionCue: str | None = Field(default=None, max_length=2000)


def words(text):
    return set(re.findall(r"[^\W_]{3,}", unicodedata.normalize("NFKC", text).casefold())) - {
        "the", "and", "for", "this", "that", "you", "what", "would", "could", "with", "have", "are",
        "how", "your", "can", "will", "from", "about", "please", "our", "was", "not", "when", "should", "prefer"}


def mentioned(people, cue, match):
    # Explicit @handles only. Check ambiguity against everyone, including self.
    handles = {}
    for person in people:
        for label in [person['label'], *person['aliases']]:
            handles.setdefault(label.casefold(), set()).add(person['subject'])
    for handle in re.findall(r'(?<![\w@])@([\w-]+)(?=\s|[,!?]|[.]?(?:$|\s))', cue):
        ids = handles.get(handle.casefold(), set())
        if len(ids) == 1 and not ids.intersection((match.observer, match.subject)):
            return next(iter(ids)), handle
    return None, None


def candidates(snapshot, match, cue, people):
    """One observer. A mention can select a topic, never change the partner."""
    other, handle = mentioned(people, cue, match)
    terms = words(cue) - words(handle or '')
    runs = {r['id']: r for r in snapshot['runs']}
    ranked = []
    for card in snapshot['cards']:
        if card['observer'] != match.observer or card['subject'] not in (match.subject, other):
            continue
        extra = card['subject'] != match.subject
        if extra and card['kind'] != 'person':
            continue
        for field, view in card['timeline'].items():
            if extra and field not in ('interests', 'preferences'):
                continue
            if view['disputed'] or field in ('aliases', 'uncertainties'):
                continue
            for group in view['current']:
                if group['tentative']:
                    continue
                facts = [f for f in group['facts'] if f['reading'] and
                         runs[f['reading']]['state'] in ('accepted', 'revised') and
                         runs[f['reading']]['basis'] == 'stated']
                value = group['value']
                if not facts or len(value.encode()) > 800:
                    continue
                overlap = len(terms & (words(value) | words(field)))
                if extra and not overlap:
                    continue
                corrected = all(f['basis'] == 'correction' for f in facts)
                ranked.append((overlap, max(f['id'] for f in facts), card['kind'], field, value, extra, corrected))
    return ranked, handle


def choose(ranked, handle, semantic=None):
    primary, secondary = [], []
    addition = None
    for overlap, _, kind, field, value, extra, corrected in sorted(ranked, reverse=True):
        fact = dict(kind=kind, field=field, value=value)
        if corrected:
            fact['basis'] = 'correction'
        if not overlap and field != 'preferred_name':
            if value == semantic and not extra and addition is None:
                addition = fact
        elif extra:
            secondary.append(dict(fact, mention=handle))
        else:
            primary.append(fact)
    if addition and not any(f['value'] == semantic for f in primary):
        primary.append(addition)
    return (primary[:3] + secondary[:1]) if secondary else primary[:4]


def select(snapshot, match, cue, people):
    return choose(*candidates(snapshot, match, cue, people))


class LinkedReader:
    def __init__(self, root, instance, token, semantic=None, *, interpretations=False, cards=False, unified=False):
        self.unified = unified
        if unified and (cards or interpretations):
            raise ValueError("Choose a single mode")
        if cards and (semantic is not None or interpretations):
            raise ValueError('Standing cards do not search')
        self.cards = cards
        self.interpretations = interpretations
        self.semantic = semantic
        if not re.fullmatch('[0-9a-f]{64}', token) or not re.fullmatch('[a-zA-Z0-9._:-]{1,80}', instance):
            raise ValueError('Set a local reader token and instance')
        self.root, self.instance, self.token = root, instance, token

    def valid(self, header):
        return bool(self.token and header.isascii() and secrets.compare_digest(header, 'Bearer ' + self.token))

    def lookup(self, store, match, cue, deadline):
        if not self.interpretations and self.semantic is None:
            with store.connection() as db:
                db.execute('BEGIN')
                return select(library.snapshot(db), match, cue, spaces.identities(db))
        from . import interpretation_index as index
        terms = words(cue)
        if not terms or '@' in cue:
            return []
        with store.connection() as db:
            db.execute('BEGIN')
            rows = index.eligible(db, match.observer, match.subject)
        if not rows:
            return []
        vector = None
        if self.semantic and len(rows) <= 128:
            vector = self.semantic.query(cue, deadline)
        with store.connection() as db:
            db.execute('BEGIN')
            fresh = index.eligible(db, match.observer, match.subject)
            if vector and fresh == rows and time.monotonic() < deadline:
                hit = index.nearest(db, rows, self.semantic, vector)
                if hit:
                    return [hit.projection()]
            # Never fall through to the fact reader, even with no usable vectors.
            matches = sorted(((len(terms & words(row.text)), row.id, row) for row in fresh), reverse=True)
            if matches and matches[0][0] and (len(matches) == 1 or matches[0][0] > matches[1][0]):
                return [matches[0][2].projection()]
            return []

    def project(self, query):
        try:
            item = (UnifiedQuery if self.unified else identities.Conversation if self.cards else Query).model_validate(query)
        except ValidationError:
            return None
        deadline = time.monotonic() + .175
        a, b = item.observer, item.sender
        if (a.harness != 'openclaw' or a.instance != self.instance or b.instance != self.instance or
                not (b.harness == 'openclaw' or b.harness == 'discord' and b.kind == 'human')):
            return None
        if not self.cards and 'Observatory ·' in item.cue:
            return None  # do not search using our own injected block
        pair = identities.Conversation(observer=a, sender=b)
        match = identities.resolve(self.root, pair)
        response = {'cards': None} if self.cards else {'facts': []}
        if self.unified:
            response = dict(cards=None, memories=[], mentions=[])
        if match:
            store = spaces.lookup(self.root, match.space)
            if self.unified:
                from . import recall
                response = recall.project(store, match, item, self.semantic, deadline)
                if response is None:
                    return None
            elif self.cards:
                with store.connection() as db:
                    db.execute('BEGIN')
                    response['cards'] = current_cards.project(db, match)
            else:
                response['facts'] = self.lookup(store, match, item.cue, deadline)
            if match != identities.resolve(self.root, pair):
                return None
        return dict(scope=pair.model_dump(), expiresAt=millis() + 900, **response)


def reader(grant):
    return private_reader(grant, '/local/v1/linked', 16384)


def factory():
    # Attach to an existing owner-managed installation. Never initialize or migrate here.
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
    spaces.registry(root)
    from .semantic import configured
    if os.getenv('OBSERVATORY_RECALL') == 'cards':
        return reader(LinkedReader(root, os.environ['OBSERVATORY_INSTANCE'], os.environ['OBSERVATORY_LINK_TOKEN'],
                                   cards=True))
    model = configured()
    mode = os.getenv('OBSERVATORY_RECALL', 'interpretations' if model else 'reports')
    if mode not in ('reports', 'interpretations', 'unified') or mode == 'reports' and model:
        raise ValueError('Use unified, cards, interpretations, or reports without embeddings')
    return reader(LinkedReader(root, os.environ['OBSERVATORY_INSTANCE'], os.environ['OBSERVATORY_LINK_TOKEN'],
                               model, interpretations=mode == 'interpretations', unified=mode == 'unified'))
