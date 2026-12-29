"""Diagnostic history only. Never joined into evidence, interpretations or retrieval."""
from .processor import now


LIMIT = 250


def record(db, key, item):
    # Stable event IDs make a transport retry a no-op, including its timestamp.
    db.execute('''INSERT INTO rejected_inputs(card, field, scope, event, kind, value, created)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT DO NOTHING''',
               (key, item.field, item.scope, item.event_id, item.source_kind, item.text, now()))
    db.execute('''DELETE FROM rejected_inputs WHERE id <=
                  (SELECT id FROM rejected_inputs ORDER BY id DESC LIMIT 1 OFFSET ?)''', (LIMIT,))


def reports(data):
    sources = {s['grant_id']: s for s in data['sources'] if s['grant_id']}
    runs = {r['id']: r for r in data['runs']}
    for card in data['cards']:
        for field, view in card['timeline'].items():
            if view['disputed']:
                continue
            for group in view['current']:
                if group['tentative']:
                    continue
                for fact in group['facts']:
                    if not fact['reading'] or fact['basis'] != 'stated':
                        continue
                    run = runs[fact['reading']]
                    if run['state'] in ('accepted', 'revised'):
                        yield card['id'], field, sources[run['grant_id']]


def listing(db, data):
    evidence = {}
    for card, field, source in reports(data):
        key = card, field, source['scope']
        evidence.setdefault(key, {})[source['event_id']] = source['evidence']
    groups = {}
    for row in db.execute('SELECT * FROM rejected_inputs ORDER BY id DESC'):
        card, field, scope, value = (row[k] for k in ('card','field','scope','value'))
        key = card, field, scope, value
        if key not in groups:
            originals = evidence.get(key[:3], {})
            groups[key] = dict(card=card, field=field, scope=scope, value=value, last=row['created'],
                               origins={}, events=set(), direct=len(originals),
                               originals=list(dict.fromkeys(originals.values()))[:5], exact=sum(
                                   text == value for text in originals.values()))
        group = groups[key]
        group['events'].add(row['event'])
        counts = group['origins']
        counts[row['kind']] = counts.get(row['kind'], 0) + 1
    for group in groups.values():
        group['events'] = len(group['events'])
    return sorted(groups.values(), key=lambda g: (not g['exact'],g['events'],g['last']), reverse=True)
