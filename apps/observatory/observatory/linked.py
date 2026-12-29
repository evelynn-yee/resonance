"""One local lookup per turn. No transcript store, directory export or writeback."""
import os
import re
import secrets
import time
import unicodedata
from pathlib import Path

from pydantic import Field, ValidationError

from . import identities, library, spaces
from .handoff import millis
from .private_reader import private_reader
from .storage import Store


class Query(identities.Conversation):
    cue: str = Field(max_length=2000)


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
    def __init__(self, root, instance, token, semantic=None):
        self.semantic = semantic
        if not re.fullmatch('[0-9a-f]{64}', token) or not re.fullmatch('[a-zA-Z0-9._:-]{1,80}', instance):
            raise ValueError('Set a local reader token and instance')
        self.root, self.instance, self.token = root, instance, token

    def valid(self, header):
        return bool(self.token and header.isascii() and secrets.compare_digest(header, 'Bearer ' + self.token))

    def project(self, query):
        try:
            item = Query.model_validate(query)
        except ValidationError:
            return None
        deadline = time.monotonic() + .175
        a, b = item.observer, item.sender
        if (a.harness != 'openclaw' or a.instance != self.instance or b.instance != self.instance or
                not (b.harness == 'openclaw' or b.harness == 'discord' and b.kind == 'human')):
            return None
        if 'Observatory ·' in item.cue:
            return None  # do not search using our own injected block
        pair = identities.Conversation(observer=a, sender=b)
        match = identities.resolve(self.root, pair)
        facts = []
        if match:
            store = spaces.lookup(self.root, match.space)

            def current():
                with store.connection() as db:
                    db.execute('BEGIN')
                    return candidates(library.snapshot(db), match, item.cue, spaces.identities(db))

            ranked, handle = current()
            facts = choose(ranked, handle)
            if self.semantic and len(facts) < 4 and words(item.cue) and '@' not in item.cue:
                values = [v for _, _, _, field, v, extra, _ in ranked if not extra and field != 'preferred_name']
                if values and any(not row[0] and row[3] != 'preferred_name' for row in ranked):
                    best = self.semantic.best(item.cue, values, deadline)
                    # Never hold a DB transaction during model I/O. Re-read even on timeout.
                    fresh = current()
                    facts = choose(*fresh, best if fresh == (ranked, handle) else None)
            if match != identities.resolve(self.root, pair):
                return None
        return dict(scope=pair.model_dump(), expiresAt=millis() + 900, facts=facts)


def reader(grant):
    return private_reader(grant, '/local/v1/linked', 16384)


def factory():
    # Attach to an existing owner-managed installation. Never initialize or migrate here.
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
    spaces.registry(root)
    from .semantic import configured
    return reader(LinkedReader(root, os.environ['OBSERVATORY_INSTANCE'], os.environ['OBSERVATORY_LINK_TOKEN'], configured()))
