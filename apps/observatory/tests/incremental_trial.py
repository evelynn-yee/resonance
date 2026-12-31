"""Offline cost and parity checks using the worker's actual cache."""
from observatory import incremental, llama, memory_inference, memory_models as mm


class Trial(incremental.Models):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, policy=incremental.Policy('fixture', 30, 10000), **kwargs)


def compare(n):
    """Compare whole 15-field payloads with deterministic, dense replies."""
    import os
    from observatory import dreaming
    from dream_scale import Replies
    role = memory_inference.Interpreter(provider='llama', model='dream')
    profile = llama.Profile(url=os.environ['LLAMA_ORIGIN'], model='score')
    full_replies, warm_replies = Replies(), Replies()
    full = mm.Models(role, profile, reflector=role, generate=full_replies)
    full.hybrid = False  # Compare like-for-like with the classic incremental engine.
    trial = Trial(role, profile, reflector=role, generate=warm_replies)
    items = {i:dict(id=i, value=f'I walked on outing {i}.', created='2026-01-01')
             for i in range(1, n+1)}
    items[n]['value'] = 'I cycled on the final outing.'

    def check(change, refresh=False):
        full_replies.counts.clear()
        warm_replies.counts.clear()
        expected = dreaming._fields(full, 'soul', items, lambda: None)
        with trial.cycle('fixture', refresh=refresh):
            trial.select('observer')
            actual = dreaming._fields(trial, 'soul', items, lambda: None)
            assert actual == expected
        counts = warm_replies.counts.copy()
        counts['leaf'] += trial.hits
        assert counts == full_replies.counts
        print(n, change, sum(full_replies.counts.values()), sum(warm_replies.counts.values()),
              trial.hits, flush=True)

    check('cold')
    check('unchanged')
    items[n+1] = dict(id=n+1, value='I cycled on another trip.', created='2026-01-02')
    check('append')
    del items[n]
    check('late-withdrawal')
    del items[2]
    check('early-withdrawal')
    check('refresh', refresh=True)


if __name__ == '__main__':
    import os
    from unittest.mock import patch
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    with patch.dict(os.environ, LLAMA_ORIGIN='http://localhost', clear=True):
        print('size change full trial reused')
        for size in (32, 100, 500, 1000, 5000):
            compare(size)
