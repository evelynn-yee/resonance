"""Opt-in timing and retrieval comparison. Local embedding endpoint; no chat calls."""
import math
import statistics
import time

import fact_baseline
import test_linked
from observatory import semantic

DOCS = ['I appreciate being challenged intellectually.', 'For long trips I prefer overnight trains.',
        'My favorite flower is the orchid.', 'I collect antique star charts.']
CASES = [('Do you genuinely agree with my conclusion?',0), ('Should we book a sleeper carriage?',1),
         ('Which blooms would I like?',2), ('What do I treasure from old astronomy atlases?',3),
         ('Can you push back on my argument?',0), ('What is my preferred mode of transportation for a journey?',1),
         ('What are my favorite flowers?',2), ('What would I collect from an antique shop?',3),
         ('Which overnight trains suit me?',1), ('What flower do I like?',2), ('Show me star charts',3),
         ('Do I enjoy being challenged?',0), ('How do we change a tire?',None), ('Can we discuss databases?',None),
         ('How much does a suitcase weigh?',None), ('Do you like roses?',None), ('Who won the race?',None),
         ('I prefer marigold yellow notebooks.',None), ('Good afternoon!',None), ('Is my code correct?',None), ('How do I handle criticism at work?',None)]


def run():
    model = semantic.configured()
    assert model
    model.client.close()
    model = fact_baseline.Model(model.profile, round(1000 * model.budget))
    e = test_linked.Linked()
    e.setUp()
    e.reader = fact_baseline.Reader(e.root, 'stage', 'a' * 64)
    try:
        for value, field in zip(DOCS, ['preferences','context','interests','values']):
            assert e.report(value,field=field)['state'] == 'accepted'
        for mode in (None,model):
            e.reader.semantic = mode
            samples = []
            hits = extras = 0
            for i in range(3):
                for q, target in CASES:
                    start = time.monotonic()
                    ids = [DOCS.index(f['value']) for f in e.facts(q)]
                    samples.append((time.monotonic()-start)*1000)
                    if i == 0:
                        print(q, ids)
                        hits += target in ids
                        extras += sum(j != target for j in ids)
            print('hybrid' if mode else 'word',hits,'/12',extras,'extra;',len(samples),'calls, first/median/p95/max ms',
                  *(round(n,1) for n in (samples[0], statistics.median(samples),
                    sorted(samples)[math.ceil(.95*len(samples))-1],max(samples))))
    finally:
        e.doCleanups()
        model.client.close()


if __name__ == '__main__':
    run()
