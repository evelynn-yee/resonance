"""Opt-in evaluation of the built-in synthetic cases against a local model."""
import argparse
from collections import Counter
import json

from .fixtures import EXAMPLES
from .llama import Evidence, FLAGS, Profile, Score, probe, score
from .policy import _unique


def cases():
    expected = ("KEEP KEEP KEEP KEEP SEED KEEP KEEP SEED PROTECT PROTECT "
                "PASS PASS PASS PASS REVIEW KEEP REVIEW PASS").split()
    for i, (example, action) in enumerate(zip(EXAMPLES, expected, strict=True), 1):
        yield f"{i:02}", example.evidence, example.ratings, example.flags, action


def check(profile, case):
    i,e,s,f,a = case
    # The F check and availability of a prior are local routing metadata, never prompt inputs.
    item = Evidence(evidence=e, verified_f=int(s[-1]))
    result = score(profile,item,blind=True,has_prior=EXAMPLES[int(i)-1].prior is not None)
    d = result.decision
    flags = '---'
    if d.rule != 'invalid-output' and result.raw:
        transient = Score.model_validate(json.loads(result.raw,object_pairs_hook=_unique))
        flags = ''.join(str(int(getattr(transient,k))) for k in FLAGS)
    return dict(case=i,expected=a,decision=d.action,rule=d.rule,expected_flags=f,
                flags=flags,ms=result.ms)


def summarize(rows):
    return dict(valid=sum(r['flags']!='---' for r in rows),
        matched=sum(r['decision']==r['expected'] for r in rows),
        outcomes={k:dict(Counter(r['decision'] for r in rows if r['expected']==k))
                  for k in ['KEEP','PROTECT','SEED','PASS','REVIEW']},
        flag_matches={k:sum(r['flags'][i]==r['expected_flags'][i] for r in rows)
                      for i,k in enumerate(FLAGS)},
        missed_challenges=[r['case'] for r in rows if r['expected_flags'][0]=='1' and r['flags'][0]!='1'],
        false_pass=[r['case'] for r in rows if r['decision']=='PASS' and r['expected']!='PASS'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',required=True)
    parser.add_argument('--model',required=True)
    parser.add_argument('--mode',choices=['schema','gbnf'],default='schema')
    args=parser.parse_args()
    profile=Profile(url=args.url,model=args.model,mode=args.mode)
    probe(profile)
    rows=[]
    for case in cases():
        row=check(profile,case)
        print(json.dumps(row),flush=True)
        rows.append(row)
        if row['flags']=='---':
            raise SystemExit("Invalid response; evaluation halted")
    print(json.dumps(summarize(rows)))


if __name__=='__main__':
    main()
