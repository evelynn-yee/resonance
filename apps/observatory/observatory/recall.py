"""One cue, one bounded vector lookup; no scoring, indexing, capture or model generation."""
import json
import re
import sqlite3
import time
import unicodedata
from dataclasses import replace

from . import current_cards, memory_store as ms, spaces
from .linked import words


def fold(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())


def named(directory, cues, exclude):
    names = {}
    for row in directory:
        for label in [row['label'], *row['aliases']]:
            names.setdefault(fold(label),set()).add(row['subject'])
    pattern = r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(names,key=len,reverse=True))) + r')(?!\w)'
    found = []
    for cue in cues:
        if not cue or 'Observatory ·' in cue:
            continue
        for hit in re.finditer(pattern,fold(cue)):
            ids = names[hit[0]]
            if len(ids) == 1:
                who = next(iter(ids))
                if who not in exclude and who not in found:
                    found.append(who)
                    if len(found) == 2:
                        return found
    return found


def snapshot(db, match):
    # Legacy/manual entries are authoritative, including explicit disputes and clears.
    data = current_cards.project(db, match) or {k:{} for k in current_cards.FIELDS}
    for kind in data:
        subject = match.observer if kind=='soul' else match.subject
        view = 'self' if kind=='soul' else kind
        row = db.execute("""SELECT body FROM memories WHERE kind='card' AND state='current'
                          AND subject=? AND perspective=?""", (subject, view)).fetchone()
        if not row:
            continue
        reserved = {r[0] for r in db.execute('''SELECT DISTINCT field FROM changes c JOIN library l
                          ON c.card=l.id WHERE l.subject=? AND l.kind=?''', (subject,kind))}
        for field, text in json.loads(row[0])['fields'].items():
            if text and field not in reserved and field in current_cards.FIELDS[kind]:
                data[kind][field] = [{'tentative':text}]
    return data if any(data.values()) else None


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
        subjects = named(directory,[cue,item.mentionCue],excluded)
        labels = {r['subject']:r['label'] for r in directory}
        # An explicit question about who matches a description can select a
        # card. Never use a topical match to change the identity of the speaker.
        if vector and not subjects and re.search(r'\b(who|whose|which person)\b',cue,re.I):
            candidates = {r['id']:r['subject'] for r in db.execute("""SELECT id,subject,body FROM memories
                WHERE kind='card' AND state='current' AND subject NOT IN (?,?)""",tuple(excluded))
                if any(json.loads(r['body'])['fields'].values())}
            try:
                ranks = vector.rank(db,candidates)
            except (ValueError,sqlite3.Error,OSError,AttributeError):
                ranks = []
            if ranks and ranks[0][1] >= .62:
                best, score = ranks[0]
                who = candidates[best]
                if all(score-other >= .055 for key,other in ranks if candidates[key]!=who):
                    subjects.append(who)
        for other in subjects:
            extra = snapshot(db,replace(match,subject=other))
            if extra and (extra['person'] or extra['relationship']):
                result['mentions'].append(dict(label=labels[other],person=extra['person'],
                                               relationship=extra['relationship']))
        rows = {}
        for subject, view in [(match.subject,'person'),(match.subject,'relationship'),(match.observer,'self')]:
            for key, row in ms.active(db,subject,view).items():
                rows[key] = {**row,'view':view}
        present = {fold(v if isinstance(v,str) else v['tentative']) for values in (cards or {}).values()
                   for field in values.values() for v in field}
        for key in related(db,rows,vector,cue):
            row = rows[key]
            if any(fold(row['body']) in value for value in present):
                continue
            prefix = {'person':'About the speaker: ', 'relationship':'Your side of this relationship: ',
                      'self':'About yourself: '}[row['view']]
            value = prefix + row['body']
            if len(value.encode()) <= 800:
                result['memories'].append(dict(kind=row['kind'],value=value))
                present.add(fold(row['body']))
            if len(result['memories']) == 4:
                break
        # Preserve space for the response envelope and never clip a sentence.
        while len(encode(result)) > 63000 and (result['mentions'] or result['memories']):
            (result['mentions'] or result['memories']).pop()
        return result
