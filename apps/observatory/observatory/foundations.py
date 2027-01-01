"""Dream #0 is authored background, never a receipt, stored vector or citation."""
import json
import unicodedata
from typing import Literal

from pydantic import Field, model_validator

from . import corrections, memory_store as ms, spaces
from .fields import FOUNDATIONS, HYBRID_PROJECTED, PROJECTED, THEMES
from .memory_text import WITHDRAWAL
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


class Starting(Exact):
    fields: dict[str, str] = Field(default_factory=dict, max_length=5)
    themes: list[Theme] = Field(default_factory=list, max_length=len(THEMES))


class Edit(Exact):
    subject: Identifier
    kind: Kind
    previous: int = Field(ge=0, lt=2**53)
    card: int | None = Field(default=None, ge=0, lt=2**53)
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


class Adjustment(Exact):
    subject: Identifier
    kind: Kind
    previous: int = Field(ge=0, lt=2**53)
    card: int = Field(ge=0, lt=2**53)
    source: Literal['authored', 'learned']
    field: str = Field(min_length=1, max_length=2048)
    action: Literal['tweak', 'clear', 'reset']
    value: str | None = Field(default=None, min_length=1, max_length=600)

    @model_validator(mode='after')
    def validate_action(self):
        if (self.action == 'tweak') != (self.value is not None):
            raise ValueError('Only a tweak takes a description')
        return self


class Overrides(Exact):
    card: int = Field(ge=0, lt=2**53)
    learned: dict[str, str | None]
    authored: dict[str, str | None]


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
    # Only a stable field has an unambiguous successor. Theme slots are ranks,
    # and even identical labels need not identify the same interest.
    retired = state['retired']
    start = retired.copy()
    for name in state['fields']:
        if fields.get(name):
            retired.setdefault(name,'developed')
    return retired != start


def held(db,subject,kind):
    from . import recall
    view = 'self' if kind=='soul' else kind
    return recall._held(db,subject,view)


def _permanent(state):
    return {k:v for k,v in state['retired'].items() if v!='duplicate'}


def apply(db,subject,kind,fields,dream,decisions):
    version, _, _, state = latest(db,subject,kind)
    if not version:
        return
    before = state['retired'].copy()
    prior = state.get('overrides')
    if prior and prior['learned']:
        # A newly published card may reuse every slot for a different claim.
        # End the old adjustments here; a withdrawal also invalidates them on
        # read, even before another publication or owner edit.
        _store(state,_overrides(state,_card(db,subject,kind)))
    if decisions is not None:
        state['retired'] = _permanent(state) | decisions
    _displace(state,fields)
    if state['retired']!=before or state.get('overrides')!=prior:
        _append(db,subject,kind,state,dream)


def published(db, subject, view, body, dream, decisions=None):
    """Only within the transaction publishing a successfully reviewed card."""
    kind = 'soul' if view == 'self' else view
    apply(db,subject,kind,json.loads(body)['fields'],dream,decisions)


def _card(db, subject, kind, *, fields=False):
    view = 'self' if kind == 'soul' else kind
    columns = 'id,body' if fields else 'id'
    row = db.execute(f"""SELECT {columns} FROM memories WHERE subject=? AND perspective=?
                        AND kind='card' AND state='current'""", (subject,view)).fetchone()
    if fields:
        return (row[0],json.loads(row[1])['fields']) if row else (0,{})
    return row[0] if row else 0


def _seeds(state):
    return state['fields'] | {theme_key(t['label']): Theme(**t).text for t in state['themes']}


def _overrides(state, card):
    prior = state.get('overrides', {})
    return dict(card=card, learned=prior['learned'].copy() if prior.get('card')==card else {},
                authored=prior.get('authored',{}).copy())


def _store(state, edits):
    if not edits['learned']:
        edits['card'] = 0
    if edits['learned'] or edits['authored']:
        state['overrides'] = edits
    else:
        state.pop('overrides',None)


def save(db, item):
    check_scope(db, item.subject, item.kind)
    version, _, _, old = latest(db, item.subject, item.kind)
    card, fields = _card(db,item.subject,item.kind,fields=True)
    if version != item.previous or (item.card is not None and item.card != card):
        raise Reject(409, 'The card changed. Reopen it before editing.')
    state = item.model_dump(include={'fields','themes'})
    state['retired'] = old['retired'].copy() if state['themes']==old['themes'] else _permanent(old)
    _displace(state,fields)
    # Editing or removing a starting value ends its adjustment; editing an
    # unrelated value never reactivates a cleared one.
    edits = _overrides(old,card)
    before, after = _seeds(old), _seeds(state)
    edits['authored'] = {k:v for k,v in edits['authored'].items() if before[k]==after.get(k)}
    _store(state,edits)
    if state != old:
        _append(db, item.subject, item.kind, state)


def _editable(text):
    return bool(text) and not corrections.risky(text) and not WITHDRAWAL.search(text)


def _validate(original, value):
    if not _editable(original) or (value is not None and
            (len(value)>600 or not _editable(ms.check_text(value)))):
        raise ValueError('Use a short description, not a permission or withdrawal')


def _size(result):
    return len(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode())


def _project(db, subject, kind, current, state, card):
    from . import recall
    view = 'self' if kind == 'soul' else kind
    if held(db,subject,kind) or recall._stale(db,subject,view,card):
        return current, [], True
    result, reserved, entries = current.copy(), current.copy(), []
    seeds, edits = _seeds(state), _overrides(state,card)
    retired = state['retired']
    occupied = set()

    def show(source, field, slot, original):
        editable = _editable(original)
        adjusted = field in edits[source] and editable
        value = edits[source][field] if adjusted else original
        if adjusted and value is not None and not _editable(value):
            # A newer safety rule can invalidate previously accepted wording.
            # Keep it hidden and allow the owner to reset it.
            value = None
        if adjusted or source=='authored':
            # Reserve the longer version, even on Clear. Reset must always fit
            # without clipping another field or evicting a later theme.
            base = current.get(slot, [dict(foundation=original)])
            changed = [dict(foundation=value)] if value is not None else []
            reserved[slot] = max(base,changed,key=_size)
            if _size(reserved)>20000:
                del reserved[slot]
                return
            if changed:
                result[slot] = changed
            else:
                result.pop(slot,None)
        entries.append(dict(source=source, field=field, slot=slot, original=original,
                            value=value, adjusted=adjusted, editable=editable))

    for slot, (entry,) in current.items():
        text = entry['tentative']
        if slot in THEMES:
            name = _title(text)
            occupied.add(name)
            if name in seeds and name not in retired and corrections.historical(text) and _editable(text):
                del result[slot]
                continue
        show('learned',slot,slot,text)
    # Even a cleared learned slot remains occupied. Never fill it with an older
    # value or renumber other learned themes. Overflow shadows seeds only here.
    free = iter(slot for slot in THEMES if slot not in current)
    for field, text in seeds.items():
        if field in retired or field in current or field in occupied or corrections.risky(text):
            continue
        slot = next(free,None) if field.startswith('theme:') else field
        if slot is not None:
            show('authored',field,slot,text)
    return result, entries, False


def compose(db, subject, kind, current):
    """Direct pair only. The caller has already applied learned visibility gates."""
    version, _, _, state = latest(db,subject,kind)
    if not version:
        return current
    card = _card(db,subject,kind)
    return _project(db,subject,kind,current,state,card)[0]


def _owner(db,subject,kind,state):
    from . import recall
    card = _card(db,subject,kind)
    learned = recall.card(db,subject,kind)
    current, entries, blocked = _project(db,subject,kind,learned,state,card)
    return dict(card=card,current=current,entries=entries,blocked=blocked)


def adjust(db, item):
    check_scope(db,item.subject,item.kind)
    version, _, _, state = latest(db,item.subject,item.kind)
    owner = _owner(db,item.subject,item.kind,state)
    if version != item.previous or owner['card'] != item.card or owner['blocked']:
        raise Reject(409, 'Card changed or under review. Reopen it before editing.')
    entry = next((e for e in owner['entries'] if (e['source'],e['field'])==(item.source,item.field)),None)
    if not entry or not entry['editable']:
        raise Reject(409, 'This value is unavailable or protected.')
    edits = _overrides(state,item.card)
    values = edits[item.source]
    if item.action=='reset':
        if item.field not in values:
            raise Reject(409, 'There is no adjustment to reset.')
        del values[item.field]
    else:
        try:
            _validate(entry['original'],item.value)
        except ValueError:
            raise Reject(422, 'Use a short description, not a permission or withdrawal.') from None
        values[item.field] = item.value
    _store(state,edits)
    # Never let a longer adjustment silently evict a different visible value.
    visible = {(e['source'],e['field']) for e in owner['entries']}
    after = _owner(db,item.subject,item.kind,state)
    if not visible <= {(e['source'],e['field']) for e in after['entries']}:
        raise Reject(422, 'The card is full. Try shorter wording.')
    _append(db,item.subject,item.kind,state)


def describe(db, subject, kind, before=2**63-1):
    check_scope(db,subject,kind)
    version,created,dream,state = latest(db,subject,kind,before)
    older = db.execute('SELECT 1 FROM foundation_versions WHERE subject=? AND kind=? AND id<? LIMIT 1',
                       (subject,kind,version)).fetchone()
    today = state if before==2**63-1 else latest(db,subject,kind)[3]
    return dict(subject=subject,kind=kind,version=version,created=created,dream=dream,older=bool(older),
                theme_status=[state['retired'].get(theme_key(t['label'])) for t in state['themes']],
                slots=FOUNDATIONS[kind],**_owner(db,subject,kind,today),**state)


def _verify_overrides(db, subject, kind, state, edits):
    seeds = _seeds(state)
    for field, value in edits.authored.items():
        _validate(seeds[field],value)
    if bool(edits.card) != bool(edits.learned):
        raise ValueError('Unbound override')
    if edits.learned:
        view = 'self' if kind == 'soul' else kind
        row = db.execute("""SELECT body FROM memories WHERE id=? AND subject=? AND perspective=?
                            AND kind='card'""", (edits.card,subject,view)).fetchone()
        if not row:
            raise ValueError('Missing card')
        body = json.loads(row[0])
        allowed = HYBRID_PROJECTED if 'journal' in body else PROJECTED
        if not edits.learned.keys() <= set(allowed[kind]):
            raise ValueError('Unknown field')
        for field,value in edits.learned.items():
            _validate(body['fields'][field],value)


def verify(db, *, root):
    for subject,kind,body in db.execute('SELECT subject,kind,body FROM foundation_versions ORDER BY id'):
        if root:
            raise RuntimeError('Foundations belong to an observer only')
        try:
            check_scope(db,subject,kind)
            state = json.loads(body)
            retired = state.pop('retired')
            if 'overrides' in state:
                edits = Overrides.model_validate(state.pop('overrides'))
                _verify_overrides(db,subject,kind,state,edits)
            if set(state) != {'fields','themes'}:
                raise ValueError('Invalid foundation keys')
            edit = Edit(subject=subject,kind=kind,previous=0,**state)
            labels = {theme_key(t.label) for t in edit.themes}
            if not isinstance(retired,dict) or any(
                    (k not in FOUNDATIONS[kind] and not k.startswith('theme:')) or
                    (v not in ('developed','displaced') and not (v=='duplicate' and k in labels))
                    for k,v in retired.items()):
                raise ValueError('Invalid displacement')
        except (ValueError,KeyError,TypeError,AttributeError,Reject) as exc:
            raise RuntimeError('Invalid foundation history') from exc
