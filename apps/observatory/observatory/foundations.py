"""Dream #0 is authored background, never a receipt, stored vector or citation."""
import json
import unicodedata
from typing import Literal

from pydantic import Field, model_validator

from . import corrections, memory_store as ms, spaces
from .fields import FOUNDATIONS, THEMES
from .identities import Exact
from .policy import Identifier
from .processor import Reject, now

Kind = Literal['soul', 'person', 'relationship']


def key(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def theme_key(label):
    return 'theme:' + key(label)


class Theme(Exact):
    label: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=600)

    @property
    def text(self):
        return self.label + ': ' + self.value


class Edit(Exact):
    subject: Identifier
    kind: Kind
    previous: int = Field(ge=0, lt=2**53)
    fields: dict[str, str] = Field(max_length=5)
    themes: list[Theme] = Field(max_length=len(THEMES))

    @model_validator(mode='after')
    def validate_values(self):
        if not self.fields.keys() <= set(FOUNDATIONS[self.kind]):
            raise ValueError('Unknown foundation field')
        seen = {key(f.replace('_', ' ')) for f in FOUNDATIONS[self.kind]}
        for theme in self.themes:
            label = key(theme.label)
            if (label in seen or label.replace('_',' ') in seen or ':' in label or label == 'reflection'
                    or not theme.label.strip() or not theme.value.strip()):
                raise ValueError('Use unique custom labels')
            seen.add(label)
        for text in [*self.fields.values(), *(item.text for item in self.themes)]:
            if len(text) > 600 or corrections.risky(ms.check_text(text)):
                raise ValueError('Use short descriptions, not authorizations')
        return self


def check_scope(db, subject, kind):
    if (kind not in FOUNDATIONS or (subject == spaces.agent_id(db)) != (kind == 'soul')
            or not db.execute('SELECT 1 FROM identities WHERE subject=?', (subject,)).fetchone()):
        raise Reject(422, 'Choose the observer for Soul or an existing contact for Person and Relationship.')


def latest(db, subject, kind, before=2**63-1):
    row = db.execute('''SELECT id,created,dream,body FROM foundation_versions
        WHERE subject=? AND kind=? AND id<? ORDER BY id DESC LIMIT 1''', (subject,kind,before)).fetchone()
    if not row:
        return 0, None, None, dict(fields={}, themes=[], retired={})
    return row[0],row[1],row[2],json.loads(row[3])


def _append(db, subject, kind, state, dream=None):
    db.execute('''INSERT INTO foundation_versions(subject,kind,created,dream,body)
                  VALUES(?,?,?,?,?)''', (subject,kind,now(),dream,json.dumps(state,ensure_ascii=False)))


def _title(text):
    return theme_key(text.removeprefix('Reflection: ').partition(': ')[0])


def _displace(state, fields):
    retired = state['retired']
    start = retired.copy()
    for name in state['fields']:
        if fields.get(name):
            retired.setdefault(name,'developed')
    learned = {_title(fields[slot]) for slot in THEMES if fields.get(slot)}
    free = sum(not fields.get(slot) for slot in THEMES)
    for item in state['themes']:
        name = theme_key(item['label'])
        if name in retired and retired[name]!='duplicate':
            continue
        if name in learned:
            retired[name] = 'developed'
        elif name in retired:
            continue
        elif free:
            free -= 1
        else:
            retired[name] = 'displaced'
    return retired != start


def held(db,subject,kind):
    from . import recall
    view = 'self' if kind=='soul' else kind
    return recall._held(db,subject,view) or db.execute("""SELECT 1 FROM experiences WHERE subject=?
            AND perspective=? AND state IN ('pending','review') LIMIT 1""",(subject,view)).fetchone() is not None


def _permanent(state):
    return {k:v for k,v in state['retired'].items() if v!='duplicate'}


def apply(db,subject,kind,fields,dream,decisions):
    version, _, _, state = latest(db,subject,kind)
    if not version:
        return
    before = state['retired'].copy()
    if decisions is not None:
        state['retired'] = _permanent(state) | decisions
    _displace(state,fields)
    if state['retired']!=before:
        _append(db,subject,kind,state,dream)


def published(db, subject, view, body, dream, decisions=None):
    """Only within the transaction publishing a successfully reviewed card."""
    kind = 'soul' if view == 'self' else view
    apply(db,subject,kind,json.loads(body)['fields'],dream,decisions)


def save(db, item):
    check_scope(db, item.subject, item.kind)
    version, _, _, old = latest(db, item.subject, item.kind)
    if version != item.previous:
        raise Reject(409, 'The foundation changed. Reopen it before editing.')
    state = item.model_dump(include={'fields','themes'})
    state['retired'] = old['retired'].copy() if state['themes']==old['themes'] else _permanent(old)
    # Removing a value is an explicit owner withdrawal; no automatic fallback
    # to an earlier revision. Changing a different slot never reactivates it.
    view = 'self' if item.kind == 'soul' else item.kind
    row = db.execute("""SELECT body FROM memories WHERE subject=? AND perspective=?
                     AND kind='card' AND state='current'""", (item.subject,view)).fetchone()
    if row:
        _displace(state,json.loads(row[0])['fields'])
    if state != old:
        _append(db, item.subject, item.kind, state)


def compose(db, subject, kind, current):
    """Enrich the direct pair only, after hold/staleness gates. No writes."""
    version, _, _, state = latest(db, subject, kind)
    if not version:
        return current
    view = 'self' if kind == 'soul' else kind
    # Withhold seeds while a potential correction is unreviewed or has not
    # yet been considered by a dream. Never inspect held wording here.
    if db.execute('''SELECT 1 FROM experiences WHERE subject=? AND perspective=?
                     AND state IN ('pending','review') LIMIT 1''', (subject,view)).fetchone():
        return current
    if db.execute('''SELECT 1 FROM memories WHERE subject=? AND perspective=? AND kind='interpretation'
            AND state='current' AND id>coalesce((SELECT id FROM memories WHERE subject=? AND perspective=?
            AND kind='card' AND state='current'),0) LIMIT 1''', (subject,view,subject,view)).fetchone():
        return current
    result = current.copy()
    retired = state['retired']
    def add(slot, text):
        if slot in result or corrections.risky(text):
            return
        result[slot] = [dict(foundation=text)]
        # Stay inside the same per-card envelope as hybrid publication. Do
        # not trim learned context or send partial sentences to fit a seed.
        if len(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()) > 20000:
            del result[slot]
    for field in FOUNDATIONS[kind]:
        if field in state['fields'] and field not in retired:
            add(field,state['fields'][field])
    free = iter(slot for slot in THEMES if slot not in current)
    for item in state['themes']:
        if theme_key(item['label']) not in retired:
            slot = next(free,None)
            if slot is None:
                break
            add(slot,Theme(**item).text)
    return result


def describe(db, subject, kind, before=2**63-1):
    from . import recall
    check_scope(db,subject,kind)
    version,created,dream,state = latest(db,subject,kind,before)
    older = db.execute('SELECT 1 FROM foundation_versions WHERE subject=? AND kind=? AND id<? LIMIT 1',
                       (subject,kind,version)).fetchone()
    return dict(subject=subject,kind=kind,version=version,created=created,dream=dream,older=bool(older),
                theme_status=[state['retired'].get(theme_key(t['label'])) for t in state['themes']],
                slots=FOUNDATIONS[kind],current=recall.card(db,subject,kind,seeded=True),**state)


def verify(db, *, root):
    for subject,kind,body in db.execute('SELECT subject,kind,body FROM foundation_versions ORDER BY id'):
        if root:
            raise RuntimeError('Foundations belong to an observer only')
        try:
            check_scope(db,subject,kind)
            state = json.loads(body)
            retired = state.pop('retired')
            edit = Edit(subject=subject,kind=kind,previous=0,**state)
            labels = {theme_key(t.label) for t in edit.themes}
            if not isinstance(retired,dict) or any(
                    (k not in FOUNDATIONS[kind] and not k.startswith('theme:')) or
                    (v not in ('developed','displaced') and not (v=='duplicate' and k in labels))
                    for k,v in retired.items()):
                raise ValueError('Invalid displacement')
        except (ValueError,KeyError,TypeError,AttributeError,Reject) as exc:
            raise RuntimeError('Invalid foundation history') from exc
