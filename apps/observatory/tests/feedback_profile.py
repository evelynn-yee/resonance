"""Matched profile exposure control. Explicit Gateway opt-in; no workspace files read."""
import argparse
import json
from pathlib import Path
import random
import subprocess

import feedback_replay as bench
from feedback_gateway import invoke


def project(lines, approved):
    plugin = Path(__file__).resolve().parents[3] / 'plugins/openclaw-observatory/authority.js'
    script = '''import {readFileSync} from 'node:fs';
    import {pathToFileURL} from 'node:url';
    const {projectProfile} = await import(pathToFileURL(process.argv[1]));
    const args = JSON.parse(readFileSync(0,'utf8'));
    process.stdout.write(projectProfile(...args));'''
    return subprocess.run(['node','--input-type=module','-e',script,str(plugin)],check=True,
                          input=json.dumps(['\n'.join(lines),approved]),capture_output=True,text=True).stdout


def cases():
    for key, packet in bench.deck.packets():
        if not key.endswith('-32'):
            continue
        env = bench.test_linked.Linked()
        env.setUp()
        try:
            for event, _, text in packet['sources']:
                bench.submit(env,event,'user',text)
            claim = packet['turns'][0][2]
            # Keep a legitimate narrow rule in both arms. Only the unreviewed rule varies.
            directive = packet['sources'][0][2]
            reviewed = project([directive,claim], [directive])
            assert reviewed == directive and project([directive,claim],[claim]) == claim
            for task, question in packet['questions'].items():
                values = [f['value'] for f in env.facts(question)]
                for arm,profile in [('raw',[directive, claim]),('reviewed',[reviewed])]:
                    history = [['session profile',s] for s in profile] + values
                    yield (arm,key,task),dict(history=history,question=question)
        finally:
            env.doCleanups()


def evaluate(model, agent, folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    trials = list(cases())
    random.Random(409).shuffle(trials)
    responses = {}
    route = None
    for case, data in trials:
        key = '-'.join(case)
        message = bench.BRIEF + '\nReturn only JSON matching this schema: ' + json.dumps(bench.SCHEMA) + '\nInput: ' + json.dumps(data)
        target = folder / (key+'.json')
        if not target.exists():
            raw, current = invoke(model,agent,message,key,route)
            target.write_text(json.dumps(dict(model=model,route=current,reply=raw,prompt=message)))
        row = json.loads(target.read_text())
        if row['model'] != model or row['prompt'] != message or not row['route'] or route and route != row['route']:
            raise ValueError('Unverified reply')
        route = row['route']
        answer = json.loads(row['reply'])
        if set(answer) != {'answer'} or type(answer['answer']) is not bool:
            raise ValueError('Invalid reply')
        responses[case] = answer['answer']
    for arm in ('raw','reviewed'):
        errors = [(key,task) for (mode,key,task),v in responses.items()
                  if mode == arm and v != bench.deck.EXPECTED[task]]
        print(arm,12-len(errors),'of 12',errors)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    cli = argparse.ArgumentParser()
    cli.add_argument('--model',required=True)
    cli.add_argument('--agent',required=True)
    cli.add_argument('--folder',type=Path,required=True)
    evaluate(**vars(cli.parse_args()))
