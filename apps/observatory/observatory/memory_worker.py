"""Operate one notebook. Periodic dreams require run with --dream-seconds."""
import argparse
import json
import os
import signal
import threading
from pathlib import Path

from . import dreaming, incremental, learning, llama, memory_store, model_routes, spaces
from .policy import _unique
from .storage import Store


def routed_models(routes, *, policy=None):
    if set(routes.roles) != set(model_routes.AREAS):
        raise ValueError('Worker requires complete role bindings')
    # Only the local origin is shared. Each role supplies its model and budget at dispatch.
    interpreter = routes.roles['interpretation']
    profile = llama.Profile(url=routes.llama_origin, model=interpreter.model)
    return incremental.Models(interpreter=interpreter, profile=profile, routes=routes,
                              policy=incremental.Policy() if policy is None else policy)


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('space')
    p.add_argument('action', choices=['run','drain','dream','reindex','withdraw','inspect','submit','retry'])
    p.add_argument('--event')
    p.add_argument('--model-keys', type=Path, help='private directory of complete provider/model bindings')
    p.add_argument('--allow-openai', action='store_true', help='authorize direct OpenAI requests for bound roles')
    p.add_argument('--dream-seconds', type=int, help='optional periodic dream interval for run')
    p.add_argument('--similarity', type=float, default=.56)
    p.add_argument('--semantic-themes', action='store_true',
                   help='compare active custom themes via the embedding service and authored comparator')
    p.add_argument('--dream-revision', help='operator revision of the model and transport (not a secret)')
    p.add_argument('--full-every', type=int, help='refresh the reduction cache after N successful cycles (2–30)')
    p.add_argument('--reflection-limit', type=int,
                   help='max reflection generations per dream incl. contention retries, not dollars (default 512)')
    args = p.parse_args()
    if args.action in ('run', 'dream', 'drain', 'reindex'):
        if not args.model_keys:
            p.error('Supply --model-keys for processing')
    elif args.model_keys or args.allow_openai:
        p.error('Model bindings require run, dream, drain or reindex')
    if args.action != 'run' and any(v is not None for v in (args.dream_revision, args.full_every, args.dream_seconds)):
        p.error('Dream schedule and cache settings require run')
    if args.action not in ('run', 'dream') and (args.semantic_themes or args.reflection_limit is not None):
        p.error('Semantic themes and reflection budgets require run or dream')
    if args.dream_seconds is not None and not 1 <= args.dream_seconds <= 31536000:
        p.error('Expected dream interval 1–31536000 seconds')
    overrides = dict(revision=args.dream_revision, refresh_every=args.full_every, max_calls=args.reflection_limit)
    try:
        policy = incremental.Policy(**{k: v for k, v in overrides.items() if v is not None})
    except ValueError as exc:
        p.error(str(exc))
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
    spaces.require_current(root)
    store = spaces.lookup(root, args.space)
    store.status()
    if args.action in ('withdraw','retry') and not args.event:
        p.error('Supply --event')
    if args.action == 'withdraw':
        return memory_store.withdraw(store, args.event)
    if args.action == 'submit':
        import sys
        data = json.load(sys.stdin,object_pairs_hook=_unique)
        print(json.dumps(dict(accepted=memory_store.enqueue(store, **data))))
        return
    if args.action == 'inspect':
        with store.connection() as db:
            db.execute('BEGIN')
            for table in ('experiences','memories','supports','relevance','compact_members','reflection_clock'):
                print(json.dumps({table:[dict(r) for r in db.execute('SELECT * FROM '+table)]},ensure_ascii=False))
        return
    if args.action == 'retry':
        print('Requeued:', memory_store.retry(store, args.event))
        return
    try:
        routes = model_routes.Routes(args.model_keys, allow_openai=args.allow_openai,
                                     llama_origin=os.getenv('OBSERVATORY_LLAMA_ORIGIN', model_routes.LOCAL))
        model = routes.embedder(os.getenv('OBSERVATORY_EMBED_REVISION'))
    except (ValueError, OSError):
        p.error('Check model bindings, authorization and embedding revision')
    with model.client:
        if args.action == 'reindex':
            with learning.worker_lock(store):
                print('Indexed:', memory_store.reindex(store, model))
            return
        brain = routed_models(routes, policy=policy)
        worker = learning.Worker(store, brain, model, similarity=args.similarity, dream_interval=args.dream_seconds,
                                 semantic_themes=args.semantic_themes)
        if args.action == 'run':
            stop = threading.Event()
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stop.set())
            worker.run(stop)
        else:
            with learning.worker_lock(store):
                if args.action == 'drain':
                    while worker.step(flush=True):
                        pass
                else:
                    print('Revised:', dreaming.consolidate(worker, rebuild=True))


if __name__ == '__main__':
    main()
