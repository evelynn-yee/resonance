"""Paired synthetic histories on explicitly selected local models. No remote fallback."""
import argparse
import hashlib
import json
from pathlib import Path

import episode_cases as cases
from episode_holdout import ART
from observatory import dreaming, learning, llama, memory_worker, model_routes, verify
from test_capture_binding import Binding


def run(name, bursts, enabled, brain, embedder, *, reflect=True):
    book = Binding()
    book.setUp()
    try:
        if enabled:
            book.sql('UPDATE notebook SET capture=1,episodes=1,generation=generation+1')
            binding = book.read()['binding']
        else:
            binding = book.enable()
        writer = learning.Capture(book.root,'stage','b'*64,[book.sid],'synthetic',episode_mode=enabled)
        worker = learning.Worker(book.store,brain,embedder)
        for stage, pairs in enumerate(bursts,1):
            for index,(human,reply) in enumerate(pairs):
                event = hashlib.sha256(f'{name}-{stage}-{index}'.encode()).hexdigest()
                item = dict(book.pair,text=human,binding=binding,event=event)
                if enabled:
                    item.update(thread='f'*64,reply=reply)
                if writer.project(item) != {'accepted':True}:
                    raise ValueError('Rejected synthetic exchange')
            while worker.step(flush=True):
                pass
            def emit(*, stage=stage, **data):
                print(json.dumps(dict(case=name,episodes=enabled,stage=stage,**data),ensure_ascii=False),flush=True)
            emit(readings=book.sql('''SELECT e.rowid,e.perspective,e.state,e.reason,m.id,m.body,
                 substr(coalesce(x.episode,v.episode),1,8) FROM experiences e LEFT JOIN exchanges x USING(event)
                 LEFT JOIN episode_views v USING(event) LEFT JOIN memories m USING(event) ORDER BY e.rowid'''))
            if reflect:
                try:
                    dreaming.consolidate(worker)
                except (ValueError, llama.Failure) as exc:
                    emit(failure=type(exc).__name__)
                    verify.verify(book.root)
                    continue
                cards = {k:json.loads(b) for k,b in book.sql(
                    "SELECT perspective,body FROM memories WHERE kind='card' AND state='current'")}
                emit(cards=cards,wire=book.read()['cards'])
            verify.verify(book.root)
    finally:
        book.doCleanups()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-keys', required=True, type=Path)
    p.add_argument('--embed-revision', required=True)
    args = p.parse_args()
    routes = model_routes.Routes(args.model_keys)
    if any(r.provider != 'llama' for r in routes.roles.values()):
        p.error('Use local bindings for every role')
    brain = memory_worker.routed_models(routes)
    embedder = routes.embedder(args.embed_revision)
    for name,bursts in [('art',ART),('teaching',cases.TEACH),('editing',cases.EDIT)]:
        for enabled in (False,True):
            run(name,bursts,enabled,brain,embedder)
    run('controls',[cases.CONTROLS],True,brain,embedder)
    human,replies = cases.ENDING
    for i,reply in enumerate(replies):
        run(f'response-{i}',[[(human,reply)]],True,brain,embedder,reflect=False)


if __name__ == '__main__':
    main()
