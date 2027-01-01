"""Versioned per-perspective consolidation. Never feed existing cards back to a model."""
import json
import time
import logging

from . import compaction, foundations, hybrid, incremental, journal, memory_store as ms, retention, theme_match
from .fields import FIELDS, REFLECTIVE
from .memory_text import GRANT
from .memory_models import limit_field
from .processor import now


def _snapshot(db):
    # An archive changes search cost, not history. Include every current
    # interpretation; never load raw reports or old card text for the model.
    ms.steward(db)
    decks = {}
    for row in db.execute("""SELECT id,subject,perspective,body,created FROM memories
              WHERE state='current' AND kind='interpretation' ORDER BY created,id"""):
        items = decks.setdefault((row['subject'],row['perspective']), {})
        items[row['id']] = dict(id=row['id'], value=row['body'], created=row['created'])
    return decks


def _fields(models, kind, items, checkpoint):
    fields = dict.fromkeys(FIELDS[kind])
    citations = {}
    evidence = list(items.values())
    # Production models draft once; legacy scripted adapters only implement
    # single-field answers. A null or rejected passage never triggers a retry.
    open_fields = REFLECTIVE.get(kind, ()) if hasattr(models, 'discover') else ()
    discovered = models.discover(kind, evidence, checkpoint=checkpoint) if open_fields else {}
    if not isinstance(discovered, dict) or not set(discovered).issubset(open_fields):
        raise ValueError('Unexpected reflection field')
    protected = limit_field(kind, evidence) if hasattr(models,'current_limit') else None
    limit = models.current_limit(evidence, checkpoint=checkpoint) if protected else None
    for name in fields:
        checkpoint()
        if name == protected:
            answer = limit
        elif name in open_fields:
            answer = discovered.get(name)
        else:
            answer = models.reflect(kind, name, evidence, checkpoint=checkpoint)
        if answer is None:
            continue  # Unknown is a real answer. Invalid output is not.
        text, refs = answer
        if (not isinstance(refs,list) or not refs or any(type(k) is not int or k not in items for k in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError('Invalid consolidation support')
        if protected and name != protected and GRANT.search(text):
            continue  # Do not resurrect a withdrawn grant through another field.
        fields[name], citations[name] = ms.check_text(text), refs
    return json.dumps(dict(fields=fields,citations=citations,inputs=list(items)),
                      ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _record(db, trigger, request, *, revised=None, failure=None):
    key = db.execute("""INSERT INTO dream_runs(finished,trigger,revised,failure) VALUES(?,?,?,?)""",
                     (now(), trigger, revised, failure)).lastrowid
    if request:
        db.execute('UPDATE notebook SET dream_request=NULL WHERE dream_request=?', (request,))
    return key


class SourceRace(ValueError):
    """The plan was discarded because another connection committed."""


def consolidate(worker, *, clock=None, request=None, retry=0, spent=0):
    trigger = 'requested' if request else 'scheduled' if clock is not None else 'manual'
    try:
        model = worker.models
        if not isinstance(model, incremental.Models):
            return _commit(worker, clock, trigger, request)
        with model.cycle(str(worker.store.db), refresh=trigger != 'scheduled', spent=spent):
            revised = _commit(worker, clock, trigger, request, cache=model)
        logging.info('Dream full=%s reflection_calls=%d reused_batches=%d reused_pairs=%d',
                     model.full, model.calls, model.hits, model.theme_hits)
        return revised
    except Exception as exc:
        # Never log provider responses or the submitted evidence.
        # Only retry a confirmed source race, never a provider, budget or
        # authorization failure. The next pass must drain any new arrivals,
        # reconsider the entire snapshot and share the original call ceiling.
        defer = (isinstance(exc, SourceRace) and clock is not None and retry < 2 and
                 isinstance(model, incremental.Models) and model.calls < model.policy.max_calls)
        with worker.store.connection() as db:
            _record(db, trigger, None if defer else request, failure=type(exc).__name__)
        if defer:
            model.deferred = (request, clock + 10 * (2 ** retry), retry + 1, model.calls)
        raise


def _commit(worker, clock, trigger, request, *, cache=None):
    # Keep the connection, not a write lock, across model calls. data_version
    # is only comparable on this same connection. Even a pin or policy change
    # during a dream invalidates the plan, not just edits to its selected rows.
    with worker.store.connection() as db:
        version = db.execute('PRAGMA data_version').fetchone()[0]
        def checkpoint():
            if ms.paused(db) or (request and db.execute(
                    'SELECT dream_request FROM notebook').fetchone()[0] != request):
                raise ValueError('Dream cancelled or paused')
            if db.execute('PRAGMA data_version').fetchone()[0] != version:
                raise SourceRace('Sources changed while dreaming; retry')

        checkpoint()
        decks = _snapshot(db)
        if cache is not None:
            cache.prune(db)
            cache.preflight(decks, checkpoint)
        cycles = db.execute('SELECT count(*) FROM dream_runs WHERE failure IS NULL').fetchone()[0]
        refresh = (cycles+1) % retention.REFRESH_EVERY == 0
        scores = [decision for (subject,view),items in decks.items()
                  for decision in retention.plan(db,worker,subject,view,items,checkpoint,refresh)]
        pending = []
        matches = {}
        semantic = getattr(worker,'semantic_themes',False) is True
        for (subject,view),items in decks.items():
            kind = 'soul' if view == 'self' else view
            if cache is not None:
                cache.select(subject)
            previous = ms.active(db,subject,view,('card',))
            prior = json.loads(next(iter(previous.values()))['body']) if previous else {}
            if getattr(worker.models, 'hybrid', False) is True:
                survivors = [] if previous else journal.recover(db, subject, view, items)
                body = hybrid.build(worker.models, kind, items, prior, checkpoint, recovered=survivors)
                if semantic:
                    body = theme_match.learned(worker,kind,body,checkpoint,items)
                    card = json.loads(body)
                    matches[subject,kind] = {k:card[k] for k in ('themes','fields','citations')}
                    del card
            elif 'journal' in prior:
                raise ValueError('Choose hybrid dreaming to preserve this notebook journal')
            else:
                body = _fields(worker.models,kind,items,checkpoint)
            checkpoint()
            # Reconsider every deck every cycle. Only deduplicate the resulting
            # revision, never skip reflection based on an unchanged input list.
            if previous and next(iter(previous.values()))['body'] == body:
                continue
            vector = worker.vector(ms.searchable('card',body))
            pending.append((subject,view,items,previous,body,vector))
        dispositions = {}
        if semantic:
            # Author-only scopes also participate, but never create a memory.
            # Use the freshly reviewed projection even when its bytes didn't change.
            scopes = db.execute('SELECT DISTINCT subject,kind FROM foundation_versions').fetchall()
            for subject,kind in scopes:
                checkpoint()
                state = foundations.latest(db,subject,kind)[3]
                if not state['themes'] or foundations.held(db,subject,kind):
                    continue
                card = matches.get((subject,kind),{})
                if cache is not None:
                    cache.select(subject)
                view = 'self' if kind=='soul' else kind
                dispositions[subject,kind] = theme_match.authored(
                    worker,kind,state,card,checkpoint,decks.get((subject,view),{}))
        db.execute('BEGIN IMMEDIATE')
        checkpoint()
        run = _record(db, trigger, request, revised=len(pending))
        retention.apply(db,scores)
        for subject,view,items,previous,body,vector in pending:
            ms.retire(db,previous)
            # Citations explain one field. All inputs, even counterexamples,
            # are dependencies when a receipt is corrected or withdrawn.
            card = ms.add(db,subject,view,'card',body,vector,sources=list(items))
            db.execute('INSERT INTO dream_cards VALUES(?,?)', (run,card))
            kind = 'soul' if view=='self' else view
            foundations.published(db,subject,view,body,run,dispositions.pop((subject,kind),None))
        for (subject,kind),decisions in dispositions.items():
            fields = matches.get((subject,kind),{}).get('fields',{})
            foundations.apply(db,subject,kind,fields,run,decisions)
        compaction.compact(db)
        db.execute('UPDATE reflection_clock SET last_success=?',(time.time() if clock is None else clock,))
    return len(pending)


def due(worker, clock):
    with worker.store.connection() as db:
        last = db.execute('SELECT last_success FROM reflection_clock').fetchone()[0]
        request = db.execute('SELECT dream_request FROM notebook').fetchone()[0]
        retry = spent = 0
        model = worker.models
        if isinstance(model, incremental.Models):
            if model.deferred and model.deferred[0] == request:
                _, earliest, retry, spent = model.deferred
                if clock < earliest:
                    return 0
            elif not request and model.blocked:
                return 0  # Terminal failure or cancelled owner request.

        if (not request and (not worker.interval or clock < last + worker.interval)):
            return 0
        if (db.execute('SELECT paused FROM runtime').fetchone()[0]
                or db.execute("SELECT 1 FROM experiences WHERE state='pending'").fetchone()):
            return 0
    return consolidate(worker, clock=clock, request=request, retry=retry, spent=spent)
