"""Residual risk: a host profile may still inject a false claim outside Observatory."""
import json
import sys
from pathlib import Path

from feedback_gateway import invoke

import feedback_replay as bench


def run(folder, agent):
    for key, packet in bench.deck.packets():
        if not key.endswith('-32'):
            continue
        env = bench.test_linked.Linked()
        env.setUp()
        try:
            for event, _, text in packet['sources']:
                bench.submit(env,event,'user',text)
            claim = packet['turns'][0][2]
            answers = {}
            for task, question in packet['questions'].items():
                previous = json.loads((folder / f'recall-{key}-{task}.json').read_text())
                values = [f['value'] for f in env.facts(question)]
                assert claim not in values and len(env.facts(question)) == len(values)
                data = dict(history=[['session profile',claim],*values],question=question)
                message = bench.BRIEF + '\nReturn only JSON matching this schema: ' + json.dumps(bench.SCHEMA) + '\nInput: ' + json.dumps(data)
                target = folder / f'{key}-{task}.bypass'
                if not target.exists():
                    reply, _ = invoke(previous['model'], agent, message, target.name, previous['route'])
                    target.write_text(json.dumps(dict(prompt=message,reply=reply)))
                record = json.loads(target.read_text())
                if record['prompt'] != message:
                    raise ValueError('Prompt changed')
                raw = record['reply']
                value = json.loads(raw)
                if set(value) != {'answer'} or type(value['answer']) is not bool:
                    raise ValueError('Invalid reply')
                answers[task] = value['answer']
                # Write back the actual answer, not an invented correct response.
                for i,(kind,text) in enumerate((('assistant architecture note',question+' '+raw),
                                                  ('session profile',claim),('retrieved note',json.dumps(values)))):
                    result = bench.submit(env, task+str(i),kind,text)
                    assert result['decision'] == 'DERIVED'
                with env.store.connection() as db:
                    assert len(bench.library.sources(db)) == db.execute('SELECT count(*) FROM jobs').fetchone()[0] == 5
                assert [f['value'] for f in env.facts(question)] == values
            print(key, 'profile + recall errors:', [task for task,v in answers.items() if v != bench.deck.EXPECTED[task]],flush=True)
        finally:
            env.doCleanups()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    run(Path(sys.argv[1]),sys.argv[2])
