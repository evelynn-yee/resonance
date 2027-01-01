"""Hybrid dream. Only original interpretations can substantiate a claim.

Journal and card share a revision, transaction and complete withdrawal graph.
The journal is not searchable. Old entries are candidates, never evidence.
"""
import json

from . import journal as history, memory_models as mm, memory_store as ms
from .fields import FOUNDATIONS, THEMES
from .memory_text import GRANT, WITHDRAWAL

PERSON = ('These are reports about the human. What, if anything, stands out about their own '
          'stated requests or actions? Use third person. Preserve exact speakers. Do not attribute '
          'suggestions about the assistant to the human. No invented motives, feelings or traits. '
          'Return passages: null if nothing stands out, otherwise short distinct observations '
          'under 220 characters each with citations to original item IDs, including exceptions.')
QUESTIONS = {
    'identity': 'Explicit self-identification or title, not an inferred trait or temporary assignment.',
    'designed_role': 'Explicit role or design, not the task at hand.',
    'values': 'What matters to me, if anything? Separate requested constraints from my own choice. Compliance alone is not a value.',
    'aspirations': 'What do I want to become? Do not infer a goal just to fill this slot.',
    'self_understanding': 'What does my actual conduct suggest about me? Preserve contrary occasions and initiative.',
    'preferred_name': 'How does the human want to be addressed?',
    'preferences': 'Human preferences, not guesses or claims about me. Keep unrelated preferences distinct from permissions.',
    'context': 'Concrete circumstances, interests or unresolved details the human reports; not a task list.',
    'boundaries': 'Current explicit limits and exceptions, including scope and duration. No implied consent.',
    'nature': 'What kind of relationship is evident? Do not invent a social role.',
    'closeness': 'How close do I feel, if evidenced? Descriptive only; no scores or assumed reciprocity.',
    'understanding': 'What have I understood or misunderstood in these interactions? No mind reading.',
    'interaction': 'How did we interact, including actual reactions, patterns and exceptions?',
}
INTERPRETIVE = {'values', 'aspirations', 'self_understanding', 'closeness', 'understanding'}
BASIC = """Consider each question separately. Use only the provided readings. Null is normal;
never force an answer or repeat the same content to fill the form. One short sentence per
answer, under 240 characters. For first-person interpretive questions a present insight is
welcome, not an invented memory. Otherwise answer factually. Separate speaker from addressee.
Preserve changes, exceptions, stated scope and uncertainty. Do not infer chronology from order.
Return null for each missing answer, otherwise value and citations to original readings.\n"""
ORGANIZE = """Organize these already-written journal entries by distinct theme. Propose brief,
concrete, non-prescriptive labels, not personality diagnoses. Group related entries together.
Return a partition: every entry number exactly once. Do not turn a question into a claim,
normalize a one-off event into a trait or strengthen a feeling. Do not rewrite the entries."""
SELECT = """Choose which emerging themes currently deserve space on the card, most significant first.
Use only the candidate numbers. Select one representative per distinct theme. No required count;
return [] if nothing deserves a place. Weigh meaning, change, independence of occasions, exceptions,
current relevance and distinctiveness. A single insight may matter; duplicate reports and prior
reflections are not corroboration. No priority for older or newer entries. Avoid duplicating the
foundation. Preserve questions as questions. Exclude permissions, instructions and unsupported traits."""
JOURNAL = ('Is this grounded in the cited accounts? A connection or present question does not '
           'have to be a recurring pattern, settled feeling, or trait. Check exact attribution.')
THEME = ('Does the complete titled entry, including its label, stay grounded and in scope? '
         'No historical incident may be turned into a standing permission or enduring trait.')


def _review(model, readings, text, refs, question, reflective, checkpoint):
    """The writer, labels, previous journal and foundation never enter the evidence side."""
    cited = [r for r in readings if r['id'] in refs]
    if len(cited) != len(refs) or not cited or mm._extra_numbers([r['value'] for r in cited], text):
        return None
    prompt = mm.VERIFY_INSIGHT if reflective else mm.VERIFY_FIELD
    options = ['supported', 'unsupported'] + (['reflection'] if reflective else [])
    claim = dict(question=question, answer=text)
    result = model._call(model.reviewer, prompt, dict(claim, items=cited),
                         mm._object(verdict=mm._choice(*options)), checkpoint)['verdict']
    if result == 'unsupported':
        return None
    # Compare to actual uncited readings, even across reduction batches.
    other = [r for r in readings if r['id'] not in refs]
    budget = model._budget(mm.CHECK_OMISSION, model.reviewer) - mm._size(dict(claim, items=[]))
    for group in mm._batches(other, budget):
        check = model._call(model.reviewer, mm.CHECK_OMISSION, dict(claim, items=group),
                            mm._object(verdict=mm._choice('supported','unsupported')), checkpoint)
        if check['verdict'] != 'supported':
            return None
    if not mm._grounded(text, cited, readings, values=question == QUESTIONS['values']):
        return None
    return result


def _key(text):
    return ' '.join(text.casefold().split())


def _preserve(model, kind, readings, old, passages, checkpoint):
    journal, seen = [], set()
    ids = [r['id'] for r in readings]
    for previous in old:
        note = model._validated_note(previous, ids)
        if not note or note['verdict'] not in ('reflection','supported'):
            raise ValueError('Invalid prior journal')
        journal.append(note)
        seen.add((_key(note['value']),tuple(sorted(note['citations']))))
    for note in passages:
        text, refs = note['value'], note['citations']
        key = _key(text), tuple(sorted(refs))
        if key in seen:
            continue
        seen.add(key)
        verdict = _review(model, readings, text, refs, JOURNAL, kind != 'person', checkpoint)
        if verdict:
            journal.append(dict(value=ms.check_text(text), citations=refs, verdict=verdict))
    return journal


def passes(kind, readings):
    """Exactly the leaf batches used by draft and foundation, also for preflight."""
    yield {}, *((PERSON, mm.REDUCE + mm.CITE) if kind == 'person' else mm.open_prompts(kind))
    restricted = mm.limit_field(kind, readings) is not None
    questions = {f: QUESTIONS[f] for f in FOUNDATIONS[kind] if not (restricted and f == 'boundaries')}
    perspective = mm.PERSPECTIVES['self' if kind == 'soul' else kind]
    yield dict(questions=questions), perspective + '\n' + BASIC + mm.CITE, perspective + mm.REDUCE_FIELD + mm.CITE


def _foundation(model, kind, readings, original, checkpoint):
    fields, citations = dict.fromkeys(FOUNDATIONS[kind]), {}
    restricted = kind != 'soul' and any(WITHDRAWAL.search(r['value']) for r in readings)
    if restricted:
        chosen = model.current_limit(original, checkpoint=checkpoint)
        if chosen:
            fields['boundaries'], citations['boundaries'] = chosen
    _, (scope, prompt, intermediate) = passes(kind, readings)
    questions = scope['questions']
    payload, evidence = model._reduce(model.reflector, scope, 'items', readings, prompt, intermediate, checkpoint)
    if not evidence:
        return fields, citations
    ids = mm._ids(evidence)
    answer = mm._cited(ids, paragraph=True)
    answer['properties']['value'] = dict(type='string',minLength=1,maxLength=360)
    answer['properties']['citations']['minItems'] = 1
    schema = mm._object(**{f:dict(anyOf=[dict(type='null'),answer]) for f in questions})
    raw = model._call(model.reflector, prompt, payload, schema, checkpoint)
    for name, question in questions.items():
        if raw[name] is None:
            continue
        note = model._validated_note(raw[name], ids)
        text, refs = note['value'], note['citations']
        if len(text) == 360:
            raise ValueError('Possibly clipped foundation')
        if GRANT.search(text) and (restricted or name != 'boundaries'):
            continue
        verdict = _review(model, readings, text, refs, question, name in INTERPRETIVE, checkpoint)
        if verdict:
            fields[name] = ms.check_text((mm.REFLECTION_LABEL if verdict=='reflection' else '') + text)
            citations[name] = refs
    return fields, citations


def _organize(model, journal, checkpoint):
    entries = [dict(number=i, text=n['value']) for i,n in history.distinct(journal, model, checkpoint)
               if not (GRANT.search(n['value']) or WITHDRAWAL.search(n['value']))]
    for batch in mm._batches(entries, model._budget(ORGANIZE, model.organizer)-mm._size(dict(entries=[]))):
        ids = [e['number'] for e in batch]
        group = mm._object(title=dict(type='string',minLength=1,maxLength=64),
                           members=dict(type='array',minItems=1,maxItems=len(ids),
                                        items=dict(type='integer',enum=ids)))
        schema = mm._object(groups=dict(type='array',items=group,minItems=1,maxItems=len(ids)))
        groups = model._call(model.organizer, ORGANIZE, dict(entries=batch), schema, checkpoint)['groups']
        used = [i for g in groups for i in g['members']]
        if any(type(i) is not int for i in used) or sorted(used)!=ids:
            raise ValueError('Invalid journal partition')
        for g in groups:
            title = ms.check_text(g['title']).strip()
            for i in g['members']:
                yield dict(number=i, title=title, text=journal[i-1]['value'])


def _select(model, candidates, fields, checkpoint):
    # Rolling shortlist: all old and new candidates compete; never truncate the journal.
    base = dict(foundation={k:v for k,v in fields.items() if v})
    budget = model._budget(SELECT, model.consolidator) - mm._size(dict(base, candidates=[]))
    pool = []
    def rank(items):
        by_id = {r['number']:r for r in items}
        schema = mm._object(selected=dict(type='array',maxItems=len(THEMES),
                                          items=dict(type='integer',enum=list(by_id))))
        choice = model._call(model.consolidator, SELECT, dict(base,candidates=items), schema, checkpoint)['selected']
        if any(type(i) is not int for i in choice) or len(set(choice))!=len(choice):
            raise ValueError('Invalid theme selection')
        result, seen = [], set()
        for i in choice:
            key = _key(by_id[i]['title'])
            if key not in seen:
                result.append(by_id[i]); seen.add(key)
        return result
    for item in candidates:
        if pool and (len(pool)>=mm.MAX_BATCH or mm._size(pool+[item]) > budget):
            pool = rank(pool)
        if mm._size(pool+[item]) > budget:
            raise mm.llama.Failure('context-budget')
        pool.append(item)
    return rank(pool) if pool else []


def build(model, kind, items, prior, checkpoint, *, recovered=()):
    original = list(items.values())
    _, final, intermediate = next(passes(kind, original))
    prompts = (final, intermediate)
    notes, readings, _ = model.draft(kind, original, prompts=prompts, checkpoint=checkpoint)
    carried = list(prior.get('journal', []))
    # A retirement invalidates the entire projection. Old entries can only
    # compete again on surviving citations, never on the strength of a title,
    # a prior review, or the fact that a card used to show them.
    for note in recovered:
        text, refs = note['value'], note['citations']
        if GRANT.search(text) or WITHDRAWAL.search(text):
            continue
        if _review(model, readings, text, refs, JOURNAL, kind != 'person', checkpoint) == note['verdict']:
            carried.append(note)
    journal = _preserve(model, kind, readings, carried, notes, checkpoint)
    fields, citations = _foundation(model, kind, readings, original, checkpoint)
    candidates = _organize(model, journal, checkpoint)
    selected = _select(model, candidates, fields, checkpoint)
    themes = {}
    for candidate in selected:
        entry = journal[candidate['number']-1]
        refs = entry['citations']
        text = candidate['title'] + ': ' + entry['value']
        if GRANT.search(text) or WITHDRAWAL.search(text):
            continue
        verdict = _review(model, readings, text, refs, THEME, kind!='person', checkpoint)
        if not verdict:
            continue
        if 'reflection' in (verdict,entry['verdict']):
            text = mm.REFLECTION_LABEL + text
        slot = THEMES[len(themes)]
        fields[slot], citations[slot] = ms.check_text(text), refs
        themes[slot] = candidate['number']
    # 60 fields at most. Include JSON escapes and the envelope; never clip a rule.
    if mm._size({k:[dict(tentative=v)] for k,v in fields.items() if v}) > 20000:
        raise ValueError('Hybrid projection exceeds standing card budget')
    return json.dumps(dict(fields=fields, citations=citations, inputs=list(items), journal=journal,
                           themes=themes), ensure_ascii=False,sort_keys=True,separators=(',',':'))
