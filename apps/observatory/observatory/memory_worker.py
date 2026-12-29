"""Explicit one-space operator entry point. No configured schedule until run."""
import argparse
import json
import os
import signal
import subprocess
import threading
from pathlib import Path

from . import card_models, learning, llama, memory_models, memory_store, semantic, shadow, spaces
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('space')
    p.add_argument('action', choices=['run','drain','dream','reindex','withdraw','inspect','submit','retry'])
    p.add_argument('--event')
    p.add_argument('--profile', type=Path, help='private JSON scoring profile')
    p.add_argument('--interpreter', help='provider/model')
    p.add_argument('--gateway', action='store_true')
    p.add_argument('--dream-seconds',type=int)
    p.add_argument('--similarity',type=float,default=.56)
    args = p.parse_args()
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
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
            for table in ('experiences','synthesis_jobs','memories','supports','reflection_clock'):
                print(json.dumps({table:[dict(r) for r in db.execute('SELECT * FROM '+table)]},ensure_ascii=False))
        return
    if args.action == 'retry':
        # Only operational errors, never override a substantive review decision.
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            n = db.execute("""UPDATE experiences SET state='pending',attempts=0,reason=NULL
                WHERE event=? AND state='review' AND reason IS NOT NULL""",(args.event,)).rowcount
            n += db.execute("""UPDATE synthesis_jobs SET state='pending',attempts=0,reason=NULL
                WHERE memory IN (SELECT id FROM memories WHERE event=? AND state='current')
                AND state='review' AND reason IS NOT NULL""",(args.event,)).rowcount
            print('Requeued:',n)
        return
    model = semantic.configured()
    if model is None:
        p.error('Configure the embedding service')
    if args.action == 'reindex':
        print('Indexed:', memory_store.reindex(store,model))
        return
    if not args.interpreter or not args.profile:
        p.error('Explicit interpreter and scorer profile required')
    provider,name = args.interpreter.split('/',1)
    role = card_models.Role(provider=provider,model=name)
    settings = json.loads(args.profile.read_text(), object_pairs_hook=_unique)
    if 'prompt' not in settings:
        p.error('Supply a matching joint prompt')
    profile = llama.Profile(**(settings | dict(output=shadow.JOINT)))
    brain = memory_models.Models(role,profile,generate=gateway if args.gateway else None)
    worker = learning.Worker(store,brain,model,similarity=args.similarity,dream_interval=args.dream_seconds)
    if args.action == 'run':
        stop = threading.Event()
        for sig in (signal.SIGINT,signal.SIGTERM):
            signal.signal(sig,lambda *_: stop.set())
        worker.run(stop)
    elif args.action == 'drain':
        while worker.step():
            pass
    else:
        from .dreaming import consolidate
        print('Revised:',consolidate(worker))


if __name__ == '__main__':
    main()
