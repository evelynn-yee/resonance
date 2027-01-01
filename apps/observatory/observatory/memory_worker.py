"""Explicit one-space operator entry point. No configured schedule until run."""
import argparse
import json
import os
import signal
import subprocess
import threading
from pathlib import Path

from . import incremental, learning, llama, memory_inference, memory_models, memory_store, model_routes, semantic, spaces
from .policy import _unique
from .storage import Store


def gateway(role, prompt, payload, schema):
    if role.provider != 'openai' or not prompt.startswith(memory_models.COMMON):
        raise ValueError('Unapproved transport')
    message = prompt + '\nReturn JSON matching exactly this schema: ' + json.dumps(schema) + '\nInput: ' + json.dumps(payload)
    env = {k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_', 'OBSERVATORY_')) and k!='PYTHONPATH'}
    result = subprocess.run(['openclaw','infer','model','run','--gateway','--model','openai/'+role.model,
                            '--thinking','low','--json','--prompt-stdin'], input=message, text=True,
                            capture_output=True, timeout=110, check=True, env=env)
    data = json.loads(result.stdout, object_pairs_hook=_unique)
    if (not data['ok'] or data['provider'] != role.provider or data['model'] != role.model
            or data['transport'] != 'gateway' or not data['authProfileIdHash']):
        raise ValueError('Unconfirmed route')
    output, = data['outputs']
    return output['text']


def models(profile, interpreter, reflector=None, *, use_gateway=False, fit_with_interpreter=False, policy=None, hybrid=None, reflection_limit=None):
    def parse(spec):
        provider, _, name = spec.partition('/')
        return memory_inference.Interpreter(provider=provider, model=name)

    intake = parse(interpreter)
    dream = parse(reflector) if reflector is not None else None
    external = None
    if 'openai' in {intake.provider, (dream or intake).provider}:
        external = gateway if use_gateway else memory_inference.generate
    elif use_gateway:
        raise ValueError('--gateway requires an explicitly selected openai role')
    options = dict(reflector=dream, external=external, fit_with_interpreter=fit_with_interpreter)
    if hybrid is None:
        hybrid = policy is None  # Explicit incremental policy still selects classic.
    if type(hybrid) is not bool or (reflection_limit is not None and policy is not None):
        raise ValueError('Choose one reflection budget')
    if reflection_limit is not None:
        return incremental.Models(intake, profile, policy=incremental.Policy('full', 2, reflection_limit),
                                  hybrid=hybrid, reuse=False, **options)
    if policy is not None:
        return incremental.Models(intake, profile, policy=policy, hybrid=hybrid, **options)
    engine = memory_models.Models(intake, profile, **options)
    engine.hybrid = hybrid
    return engine


def routed_models(routes, *, policy=None, hybrid=None, reflection_limit=None):
    # Budget template only: no local server/profile or local model discovery required.
    if 'interpretation' not in routes.roles:
        raise ValueError('Worker requires complete role bindings')
    profile = llama.Profile(url=routes.llama_origin, model='budget', context=16384, tokens=1024, timeout=100)
    options = dict(interpreter=routes.roles['interpretation'], profile=profile, routes=routes)
    if hybrid is None:
        hybrid = policy is None
    if reflection_limit is not None:
        policy = incremental.Policy('full', 2, reflection_limit)
    if policy is not None:
        return incremental.Models(**options, policy=policy, hybrid=hybrid, reuse=reflection_limit is None)
    engine = memory_models.Models(**options)
    engine.hybrid = hybrid
    return engine


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('space')
    p.add_argument('action', choices=['run','drain','dream','reindex','withdraw','inspect','submit','retry'])
    p.add_argument('--event')
    p.add_argument('--model-keys', type=Path, help='private directory of complete provider/model bindings')
    p.add_argument('--allow-openai', action='store_true', help='authorize direct OpenAI requests in role mode')
    p.add_argument('--profile', type=Path, help='private JSON scoring profile')
    p.add_argument('--interpreter', help='provider/model')
    p.add_argument('--reflector', help='provider/model for dream writing and evidence review')
    p.add_argument('--fit-with-interpreter', action='store_true',
                   help='send source and reading to the intake model for a separate fit/safety check')
    p.add_argument('--gateway', action='store_true')
    p.add_argument('--dream-seconds',type=int)
    p.add_argument('--similarity',type=float,default=.56)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--hybrid', dest='hybrid', action='store_true', default=None,
                      help='journal, foundations and themes (default unless --incremental alone)')
    mode.add_argument('--classic', dest='hybrid', action='store_false', default=None,
                      help='use the previous field-based dream without a journal')
    p.add_argument('--semantic-themes',action='store_true',
                   help='compare active custom themes via the embedding service and authored comparator (hybrid only)')
    p.add_argument('--incremental', action='store_true', help='reuse exact first-pass batches in this worker only')
    p.add_argument('--dream-revision', help='operator revision of the model and transport (not a secret)')
    p.add_argument('--full-every', type=int, help='rebuild after N cycles including the full one (2–30)')
    p.add_argument('--reflection-limit', type=int, help='max reflection generations per dream incl. contention retries, not dollars (default 512; explicit for incremental)')
    args = p.parse_args()
    if args.model_keys and (args.action not in ('run', 'dream', 'drain', 'reindex') or args.profile is not None
                            or args.interpreter is not None or args.reflector is not None
                            or args.gateway or args.fit_with_interpreter):
        p.error('Choose a single complete model routing mode')
    if args.allow_openai and not args.model_keys:
        p.error('--allow-openai requires --model-keys')
    policy = None
    controls = (args.dream_revision, args.full_every, args.reflection_limit)
    if args.semantic_themes and (args.action not in ('run','dream') or args.hybrid is False or
                                 (args.incremental and args.hybrid is not True)):
        p.error('Semantic themes require hybrid run or dream')
    if args.hybrid is not None and args.action not in ('run','dream'):
        p.error('Dream modes require run or dream')
    reflection_limit = None
    if args.incremental:
        if args.action != 'run' or not 1 <= (args.dream_seconds or 0) <= 31536000:
            p.error('Incremental dreaming requires run and --dream-seconds')
        try:
            policy = incremental.Policy(*controls)
        except ValueError as exc:
            p.error(str(exc))
    elif args.dream_revision is not None or args.full_every is not None:
        p.error('Dream cache settings require --incremental')
    elif args.action in ('run', 'dream'):
        reflection_limit = 512 if args.reflection_limit is None else args.reflection_limit
        if not 1 <= reflection_limit <= 100_000:
            p.error('Expected reflection limit 1–100000')
    elif args.reflection_limit is not None:
        p.error('Reflection budgets require run or dream')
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
    if args.model_keys:
        try:
            routes = model_routes.Routes(args.model_keys, allow_openai=args.allow_openai,
                                         llama_origin=os.getenv('OBSERVATORY_LLAMA_ORIGIN', model_routes.LOCAL))
            model = routes.embedder(os.getenv('OBSERVATORY_EMBED_REVISION'))
        except (ValueError, OSError):
            p.error('Check model bindings, authorization and embedding revision')
    else:
        model = semantic.configured()
    if model is None:
        p.error('Configure the embedding service')
    if args.action == 'reindex':
        print('Indexed:', memory_store.reindex(store,model))
        return
    options = dict(policy=policy, hybrid=args.hybrid, reflection_limit=reflection_limit)
    if args.model_keys:
        brain = routed_models(routes, **options)
    else:
        if not args.interpreter or not args.profile:
            p.error('Explicit interpreter and scorer profile required')
        settings = json.loads(args.profile.read_text(), object_pairs_hook=_unique)
        profile = llama.Profile(**settings)
        try:
            brain = models(profile, args.interpreter, args.reflector, use_gateway=args.gateway,
                           fit_with_interpreter=args.fit_with_interpreter, **options)
        except ValueError as exc:
            p.error(str(exc))
    worker = learning.Worker(store,brain,model,similarity=args.similarity,dream_interval=args.dream_seconds,
                             semantic_themes=args.semantic_themes)
    if args.action == 'run':
        stop = threading.Event()
        for sig in (signal.SIGINT,signal.SIGTERM):
            signal.signal(sig,lambda *_: stop.set())
        worker.run(stop)
    elif args.action == 'drain':
        while worker.step(flush=True):
            pass
    else:
        from .dreaming import consolidate
        print('Revised:',consolidate(worker))


if __name__ == '__main__':
    main()
