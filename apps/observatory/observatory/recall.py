"""One cue, one optional embedding and a bounded read-only hybrid lookup."""
import json
import re
import sqlite3
import time
import unicodedata

from . import corrections, foundations, memory_store as ms, search, spaces
from .fields import PROJECTED, HYBRID_PROJECTED
from .linked import words

# Reserve 3 KiB for scope (two printable 200-code-point IDs at <=4 bytes
# each including JSON escaping, two 80-byte instances), binding and expiry.
PAYLOAD_BYTES = 65536 - 3072
MEMORY_BYTES = 900
DIRECTORY_LIMIT = 256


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


def _held(db, subject, view):
    # A missing correction is not confirmation of a previous grant. Use only
    # receipt state, never send a held claim to a reviewer or infer its topic.
    # A queued / failed exchange has no views yet and can affect either side.
    return db.execute("""SELECT 1 FROM experiences e
        WHERE e.state IN ('pending','review') AND e.subject=? AND (
            (e.perspective=? AND EXISTS (SELECT 1 FROM episode_views v WHERE v.event=e.event))
            OR (? IN ('person','relationship') AND EXISTS (
                SELECT 1 FROM exchanges x WHERE x.event=e.event AND x.episode IS NULL))) LIMIT 1""",
        (subject, view, view)).fetchone() is not None


def _stale(db, subject, view, card_id):
    # A new accepted episode cannot have been considered by an older card.
    # IDs here measure publication order only, never event chronology.
    return db.execute("""SELECT 1 FROM memories m JOIN episode_views v ON v.event=m.event
        WHERE m.subject=? AND m.perspective=? AND m.state='current' AND m.kind='interpretation'
        AND m.id>? LIMIT 1""", (subject,view,card_id)).fetchone() is not None


def card(db, subject, kind, *, seeded=False):
    view = 'self' if kind == 'soul' else kind
    if view != 'self' and _held(db,subject,view):
        return {}
    row = db.execute("""SELECT body,id FROM memories WHERE kind='card' AND state='current'
                        AND subject=? AND perspective=?""", (subject, view)).fetchone()
    if row and _stale(db,subject,view,row[1]):
        return {}
    current = _projected(db, subject, kind, json.loads(row[0])) if row else {}
    return foundations.compose(db,subject,kind,current) if seeded else current


def _projected(db, subject, kind, body):
    allowed = HYBRID_PROJECTED if 'journal' in body else PROJECTED
    result = {}
    block = True if kind == 'soul' else None
    for field, text in body['fields'].items():
        if not text or field not in allowed[kind]:
            continue
        if corrections.risky(text):
            # Soul is shared across partners. For partner cards a held or
            # conflicting sibling can veto a grant but cannot supply a rule.
            if block is None:
                block = corrections.unresolved(db, subject)
            if block:
                continue
        result[field] = [{'tentative': text}]
    return result


def snapshot(db, match):
    data = {kind: card(db, match.observer if kind == 'soul' else match.subject, kind, seeded=True) for kind in PROJECTED}
    return data if any(data.values()) else None


def described(db, vector, match):
    # A speaker match can veto a guess, never authorize a different person.
    # Older card vectors include every populated field. Do not use a vector
    # that might have matched hidden history, even on a mixed card.
    candidates = {}
    for row in db.execute("""SELECT id,subject,perspective,body FROM memories
            WHERE kind='card' AND state='current' AND perspective IN ('person','relationship')
            AND subject != ?""", (match.observer,)):
        if (_held(db,row['subject'],row['perspective']) or
                _stale(db,row['subject'],row['perspective'],row['id'])):
            continue
        body = json.loads(row['body'])
        visible = _projected(db, row['subject'], row['perspective'], body)
        populated = {k for k, v in body['fields'].items() if v}
        if populated and populated == visible.keys():
            candidates[row['id']] = row['subject']
    try:
        ranks = search.rerank(db, vector, candidates)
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


def mentions(db, match, item, vector):
    # Never guess from a partial directory (ambiguous aliases and competing
    # card scores both veto guesses). Bound Python regex and card work too.
    if db.execute('SELECT 1 FROM identities LIMIT 1 OFFSET ?', (DIRECTORY_LIMIT,)).fetchone():
        return []
    directory = spaces.identities(db)
    excluded = {match.subject, match.observer}
    subjects, explicit = named(directory, [item.cue, item.mentionCue], excluded)
    labels = {r['subject']:r['label'] for r in directory}
    if vector and not explicit and re.search(r'\b(who|whose|which person)\b', item.cue, re.I):
        if who := described(db, vector, match):
            subjects.append(who)
    result = []
    for other in subjects:
        person = card(db, other, 'person')
        relationship = card(db, other, 'relationship')
        if person or relationship:
            result.append(dict(label=labels[other], person=person, relationship=relationship))
    return result


def details(db, row, cue, terms):
    # The group representative is an original reading, not a generated
    # summary. Require a word match, not just semantic similarity, then
    # recheck membership, subject and view in the same read snapshot.
    if not row['summary'] or row['kind'] != 'interpretation' or not terms.intersection(words(row['body'])):
        return
    from . import compaction
    for detail in compaction.expand(db, row['id'], cue)[:2]:
        member = db.execute("""SELECT id,kind,body,perspective AS view FROM memories m
            JOIN compact_members cm ON cm.memory=m.id WHERE m.id=? AND cm.summary=?
            AND m.subject=? AND m.perspective=? AND m.state='current'
            AND m.kind='interpretation'""",
            (detail['id'], row['id'], row['subject'], row['view'])).fetchone()
        if member:
            yield member


def memories(db, match, cards, cue, terms, vector, deadline):
    scopes = [(match.subject,'person'), (match.subject,'relationship'), (match.observer,'self')]
    scopes = [(subject,view) for subject,view in scopes if view == 'self' or not _held(db,subject,view)]
    if not scopes:
        return []
    present = {fold(v.get('tentative') or v['foundation']) for values in (cards or {}).values()
               for field in values.values() for v in field}
    result = []

    def include(row):
        if row['kind'] != 'interpretation':
            return
        text = fold(row['body'])
        if corrections.risky(text) or any(text in value for value in present):
            return
        prefix = {'person':'About the speaker: ', 'relationship':'Your side of this relationship: ',
                  'self':'About yourself: '}[row['view']]
        value = prefix + row['body']
        if len(value.encode()) <= MEMORY_BYTES:
            result.append(dict(kind=row['kind'],value=value))
            present.add(text)

    for row in search.ranked(db, scopes, terms, vector, deadline):
        if time.monotonic() >= deadline:
            return []
        include(row)
        if len(result) == 4:
            break
        for member in details(db, row, cue, terms):
            include(member)
            if len(result) == 4:
                return result
    return result


def project(store, match, item, model, deadline):
    cue = item.cue
    terms = words(cue)
    vector = None
    if model and terms and time.monotonic() < deadline:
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
        if time.monotonic() < deadline:
            db.set_progress_handler(lambda: time.monotonic() >= deadline, 1000)
            try:
                result['memories'] = memories(db, match, cards, cue, terms, vector, deadline)
                if time.monotonic() < deadline:
                    result['mentions'] = mentions(db, match, item, vector)
            except (sqlite3.Error, TimeoutError):
                pass  # Optional index failure must not veto authorized cards.
            finally:
                db.set_progress_handler(None, 0)
            if time.monotonic() >= deadline:
                result.update(memories=[], mentions=[])
        # Preserve space for the response envelope and never clip a sentence.
        while len(encode(result)) > PAYLOAD_BYTES:
            if not result['mentions'] and not result['memories']:
                return None  # Never send a partial standing card set.
            (result['mentions'] or result['memories']).pop()
        return result
