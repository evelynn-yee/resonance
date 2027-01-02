"""Dream-time salience, not a gate on experience.

No generated claims in the score cache. A representative is a *candidate*
for reversible compaction, not evidence that two events are interchangeable.
"""
import hashlib
import json
import struct
from bisect import bisect_left

from . import memory_store as ms
from .memory_models import route_identity


NEIGHBOURS = 6
REFRESH_EVERY = 30  # successful cycles, not wall time or failed requests
RUBRIC = 'neighbourhood-1'


def _windows(vectors):
    """Include archived records, unlike the interactive search index.

    Exact within small scopes. For larger ones, find nearby signatures in
    eight sorted projections, not a dense N×N matrix. Ties on very common
    signatures include contemporaries as well as the first and last witness.
    This bounds comparisons; it is not an exhaustive clustering guarantee.
    """
    keys = list(vectors)
    if len(keys) <= 384:
        for key in keys:
            yield key, [k for k in keys if k != key]
        return
    bands = []
    for b in range(8):
        def signature(k, band=b):
            dims, blob = vectors[k][-2:]
            return sum(((blob[4*(((band + 8*i)*max(dims,128)//128) % dims)+3] >> 7) << i)
                       for i in range(16))
        signs = {k:signature(k) for k in keys}
        bands.append((signs, sorted((s,k) for k,s in signs.items())))
    for key in keys:
        near = set()
        for signs, ordered in bands:
            code = signs[key]
            pos = bisect_left(ordered, (code,key))
            near.update(k for _,k in ordered[max(0,pos-8):pos+9])
            for boundary in (bisect_left(ordered,(code,)),bisect_left(ordered,(code+1,))-1):
                near.add(ordered[boundary][1])
        yield key, sorted(near - {key})


def plan(db, worker, subject, view, items, checkpoint, refresh):
    # The exact evidence used for every score is identified by ordered IDs:
    # source text, origin and creation date cannot change in place.
    vectors = {r[0]:tuple(r[1:]) for r in db.execute('''SELECT id,model,revision,dimensions,embedding
        FROM memories JOIN memory_vectors ON id=memory WHERE state='current'
        AND kind='interpretation' AND subject=? AND perspective=? ORDER BY id''', (subject,view))}
    if vectors.keys() != items.keys():
        raise ValueError('Missing memory vector; reindex')
    cache = dict(db.execute('''SELECT memory,fingerprint FROM relevance JOIN memories ON id=memory
        WHERE subject=? AND perspective=?''',(subject,view)))
    scorer = getattr(worker.models, 'scorer', None)
    identity = [RUBRIC, route_identity(worker.models, scorer),
                getattr(getattr(worker.models, 'policy', None), 'revision', None), worker.similarity]
    for key, candidates in _windows(vectors):
        checkpoint()
        model,revision,dims,blob = vectors[key]
        if (model,revision) != (worker.embedder.profile.model, ms.revision(worker.embedder)):
            raise ValueError('Incompatible memory vectors; reindex')
        vec = ms.Vector(model, revision, struct.unpack(f'{dims}f',blob))
        ranked = vec.rank(db, candidates)
        near = [k for k,similarity in ranked if similarity >= worker.similarity][:NEIGHBOURS]
        fingerprint = hashlib.sha256(json.dumps([identity,model,revision,key,near]).encode()).hexdigest()
        if not refresh and cache.get(key) == fingerprint:
            continue
        checkpoint()
        score, redundant = worker.models.score(items[key], [items[k] for k in near], checkpoint=checkpoint)
        if type(score) is not int or not 0 <= score <= 100 or type(redundant) is not bool:
            raise ValueError('Invalid salience assessment')
        yield key, score, fingerprint, bool(near and redundant), near[0] if near else None


def apply(db, decisions):
    db.executemany('UPDATE memories SET salience=? WHERE id=?',
                   ((score,key) for key,score,*_ in decisions))
    db.executemany('INSERT OR REPLACE INTO relevance(memory,fingerprint,redundant,representative) VALUES(?,?,?,?)',
                   ((key,digest,duplicate,rep) for key,_,digest,duplicate,rep in decisions))
