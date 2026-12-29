"""One cue, one bounded vector lookup; no scoring, indexing, capture or model generation."""
import json
import re
import sqlite3
import time
import unicodedata

from . import memory_store as ms, spaces
from .fields import PROJECTED
from .linked import words

# Reserve 3 KiB for scope (two printable 200-code-point IDs at <=4 bytes
# each including JSON escaping, two 80-byte instances), binding and expiry.
PAYLOAD_BYTES = 65536 - 3072
MEMORY_BYTES = 900


def fold(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())


def named(directory, cues, exclude):
    names = {}
    for row in directory:
        for label in [row['label'], *row['aliases']]:
            if key := fold(label):
                names.setdefault(key, set()).add(row['subject'])
    if not names:
        return [], False
    pattern = r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(names,key=len,reverse=True))) + r')(?!\w)'
    found = []
    for cue in cues:
        if not cue or 'Observatory ·' in cue:
            continue
        matched = False
        # A prior exchange uses a newline between speakers. Never join their names.
        normalized = '\n'.join(fold(line) for line in cue.splitlines())
        for hit in re.finditer(pattern,normalized):
            matched = True
            ids = names[hit[0]]
            if len(ids) == 1:
                who = next(iter(ids))
                if who not in exclude and who not in found:
                    found.append(who)
                    if len(found) == 2:
                        return found, True
        # Only consult the prior exchange when the current cue names nobody.
        # Ambiguous aliases and the linked pair still count as explicit names.
        if matched:
            return found, True
    return found, False


def card(db, subject, kind):
    view = 'self' if kind == 'soul' else kind
    row = db.execute("""SELECT body FROM memories WHERE kind='card' AND state='current'
                        AND subject=? AND perspective=?""", (subject, view)).fetchone()
    if not row:
        return {}
    return {field: [{'tentative': text}] for field, text in json.loads(row[0])['fields'].items()
            if text and field in PROJECTED[kind]}


def snapshot(db, match):
    data = {kind: card(db, match.observer if kind == 'soul' else match.subject, kind) for kind in PROJECTED}
    return data if any(data.values()) else None


def described(db, vector, match):
    # A speaker match can veto a guess, never authorize a different person.
    # Older card vectors include every populated field. Do not use a vector
    # that might have matched hidden history, even on a mixed card.
    candidates = {}
    for row in db.execute("""SELECT id,subject,perspective,body FROM memories
            WHERE kind='card' AND state='current' AND perspective IN ('person','relationship')
            AND subject != ?""", (match.observer,)):
        populated = {k for k, v in json.loads(row['body'])['fields'].items() if v}
        if populated and populated.issubset(PROJECTED[row['perspective']]):
            candidates[row['id']] = row['subject']
    try:
        ranks = vector.rank(db, candidates)
    except (ValueError, sqlite3.Error, OSError, AttributeError):
        return None
    if ranks and ranks[0][1] >= .62:
        best, score = ranks[0]
        who = candidates[best]
        if who != match.subject and all(score-other >= .055 for key, other in ranks if candidates[key] != who):
            return who
    return None


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',',':')).encode()


def related(db, rows, vector, cue):
    if vector:
        try:
            hits = vector.rank(db,rows)
            return [key for key, score in hits if score >= .56]
        except (ValueError,sqlite3.Error,OSError,AttributeError):
            pass
    terms = words(cue)
    return sorted((key for key,r in rows.items() if terms & words(r['body'])),
                  key=lambda k:(len(terms & words(rows[k]['body'])), k),reverse=True)


def project(store, match, item, model, deadline):
    cue = item.cue
    vector = None
    if model and words(cue):
        try:
            values = model.query(cue, deadline)
            if values is not None and time.monotonic() < deadline:
                vector = ms.Vector.make(model,values)
        except Exception:
            pass  # Even an invalid vector must not disable standing cards.
    # All projections use one fresh read snapshot AFTER the only remote wait.
    with store.connection() as db:
        db.execute('BEGIN')
        if ms.steward(db) != match.observer:
            return None
        cards = snapshot(db,match)
        result = dict(cards=cards,memories=[],mentions=[])
        directory = spaces.identities(db)
        excluded = {match.subject,match.observer}
        subjects, explicit = named(directory, [cue, item.mentionCue], excluded)
        labels = {r['subject']:r['label'] for r in directory}
        if vector and not explicit and re.search(r'\b(who|whose|which person)\b', cue, re.I):
            if who := described(db, vector, match):
                subjects.append(who)
        for other in subjects:
            person = card(db, other, 'person')
            relationship = card(db, other, 'relationship')
            if person or relationship:
                result['mentions'].append(dict(label=labels[other], person=person, relationship=relationship))
        rows = {}
        for subject, view in [(match.subject,'person'),(match.subject,'relationship'),(match.observer,'self')]:
            for key, row in ms.active(db,subject,view).items():
                rows[key] = {**row,'view':view}
        present = {fold(v['tentative']) for values in (cards or {}).values()
                   for field in values.values() for v in field}
        for key in related(db,rows,vector,cue):
            row = rows[key]
            if any(fold(row['body']) in value for value in present):
                continue
            prefix = {'person':'About the speaker: ', 'relationship':'Your side of this relationship: ',
                      'self':'About yourself: '}[row['view']]
            value = prefix + row['body']
            if len(value.encode()) <= MEMORY_BYTES:
                result['memories'].append(dict(kind=row['kind'],value=value))
                present.add(fold(row['body']))
            if len(result['memories']) == 4:
                break
        # Preserve space for the response envelope and never clip a sentence.
        while len(encode(result)) > PAYLOAD_BYTES:
            if not result['mentions'] and not result['memories']:
                return None  # Never send a partial standing card set.
            (result['mentions'] or result['memories']).pop()
        return result
