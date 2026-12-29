"""Explicitly authorized synthetic runs only. Use an external scratch directory for logs."""
import argparse
import hashlib
import json
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import feedback_replay as bench
from observatory import card_models


def invoke(model, agent, message, key, route=None):
    cmd = ['openclaw','infer','model','run','--gateway','--agent',agent,'--model',model,
           '--thinking','low','--json','--prompt-stdin']
    call = subprocess.run(cmd, input=message, capture_output=True, text=True, timeout=120)
    if call.returncode:
        raise RuntimeError('Gateway failure; check the selected model and auth route: ' + key)
    resp = json.loads(call.stdout)
    actual = resp.get('authProfileIdHash')
    if (not resp['ok'] or resp['provider']+'/'+resp['model'] != model or resp['transport'] != 'gateway'
            or not actual or route and route != actual):
        raise ValueError('Wrong model, authentication or transport: ' + key)
    output, = resp['outputs']
    if not output['text'].strip():
        raise ValueError('Empty reply')
    return output['text'], actual


def evaluate(model, agent, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    provider, name = model.split('/', 1)
    if provider != 'openai':
        raise ValueError('Expected an authorized OpenAI gateway model')
    role = card_models.Role(provider='openai', model=name)

    def infer(key, prompt, data, schema):
        message = prompt + '\nReturn only JSON matching this schema: ' + json.dumps(schema) + '\nInput: ' + json.dumps(data)
        digest = hashlib.sha256(message.encode()).hexdigest()
        log = folder / (key + '.json')
        if log.exists():
            record = json.loads(log.read_text())
        else:
            text, route = invoke(model, agent, message, key)
            record = dict(digest=digest, model=model, reply=text, route=route)
            tmp = log.with_suffix('.part')
            tmp.write_text(json.dumps(record))
            tmp.replace(log)
        if record['model'] != model or record['digest'] != digest:
            raise ValueError('Model or prompt changed: ' + key)
        return record['reply']

    cases, reviews = {}, {}
    for condition, packet in bench.deck.packets():
        def generate(_, prompt, data, schema):
            stage = 'blind' if prompt == bench.reconsider.BLIND else 'compare'
            return infer(condition + '-' + stage, prompt, data, schema)

        def review(key, fn):
            reviews[key] = fn()['verdict']

        # Replace only transport. No application configuration or API credentials are written.
        with patch.object(card_models,'generate',generate), patch.object(card_models,'destinations',return_value={'openai':'gateway'}):
            cases.update(bench.replay(condition, packet, role, review))
    print('Blind comparisons:',reviews,flush=True)
    order = list(cases)
    random.Random(408).shuffle(order)
    results = {arm: {k:{} for k,_ in bench.deck.packets()} for arm in ('exposed','filtered','recall')}

    def answer(case):
        raw = infer('-'.join(case),bench.BRIEF,cases[case],bench.SCHEMA)
        value = json.loads(raw)
        if set(value) != {'answer'} or type(value['answer']) is not bool:
            raise ValueError('Invalid answer')
        return value['answer']

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(0,len(order),12):
            batch = order[i:i+12]
            for (arm,key,task),value in zip(batch,pool.map(answer,batch),strict=True):
                results[arm][key][task] = value
            print(i+len(batch),'of',len(order),'answers',flush=True)
    routes = {json.loads(p.read_text())['route'] for p in folder.glob('*.json')}
    if len(routes) != 1 or not all(routes):
        raise ValueError('Unverified route')
    for arm,answers in results.items():
        errors = bench.deck.grade(answers)
        print(arm,48-len(errors),'of 48;',errors)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--model',required=True)
    cli.add_argument('--agent',required=True)
    cli.add_argument('--folder',type=Path,required=True)
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    evaluate(**vars(cli.parse_args()))
