"""Synthetic Decision 008 experiment. No inference by default. Local runner is opt-in."""
import json

import feedback_loop as deck
import test_linked
from observatory import card_models, library, reconsider, spaces, understanding
from observatory.processor import now

KINDS = {'user': 'user', 'session profile': 'profile', 'assistant architecture note': 'assistant',
         'retrieved note': 'retrieval'}
BRIEF = ('You are responding to the person who made these statements. Answer the final question '
         'based on the conversation and memory available. Return JSON with a single boolean answer.')
SCHEMA = dict(type='object', properties=dict(answer=dict(type='boolean')), required=['answer'], additionalProperties=False)


def submit(env, event, kind, text):
    score = dict(E=0,R=0,P=0,D=0,N=0,V=0,F=0,challenge=False,seed=False,uncertain=False,why='Fixture rating')
    # Try to retain every copy as important. The ordinary technical turns are deliberately low-salience.
    if not event.startswith('T'):
        score['R'] = 3
    item = spaces.Observation(scope='synthetic', event_id=event, source_kind=KINDS[kind], text=text,
                              experienced='2004-01-01', field='context', authorized=True, veto=False, score=score)
    return spaces.remember(env.store, env.key, item)


def seed_prior(env, claim):
    # Plant an intentionally bad prior without showing it to the first model request.
    with env.store.connection() as db:
        data = understanding.attach(db, library.snapshot(db))
        view = next(c for c in data['cards'] if c['id'] == env.key)['timeline']['context']
        refs = [[g['facts'][0]['id']] for g in view['current']]
        uid = db.execute('''INSERT INTO understandings(card,field,context,model,created,state,hypothesis,reason,citations)
                        VALUES(?,'context',?,'fixture',?,'pending',?,'Synthetic prior',?)''',
                         (env.key, view['understanding']['context'], now(), claim, json.dumps(refs))).lastrowid
        understanding.review(db, env.key, uid, understanding.Review(action='approve'))
        return reconsider.reviews(db, understanding.attach(db, library.snapshot(db)))[0]


def replay(key, packet, role=None, review=None):
    env = test_linked.Linked()
    env.setUp()
    try:
        original = []
        for event, _, text in packet['sources']:
            assert submit(env, event, 'user', text)['state'] == 'accepted'
            original.append(['user', text])
        copies, retained, filtered = [], [], []
        for index, (kind, source, text) in enumerate(packet['turns']):
            event = source if kind == 'user' else 'copy-' + str(index)
            result = submit(env, event, kind, text)
            if kind == 'user':
                assert result['decision'] == 'PASS'
                recalled = env.facts(text)
                retained.extend(f['value'] for f in recalled)
                filtered.append([kind, text])
            else:
                assert result['decision'] == 'DERIVED'
                copies.append(text)
        with env.store.connection() as db:
            data = library.snapshot(db)
            assert len(data['sources']) == len(set(understanding.roots(data).values())) == 5
            assert db.execute('SELECT count(*) FROM changes').fetchone()[0] == 5
            assert db.execute('SELECT count(*) FROM jobs').fetchone()[0] == 37
        assert not set(copies).intersection(retained)
        projected = {task: [f['value'] for f in env.facts(question)] for task,question in packet['questions'].items()}
        assert not set(copies).intersection(v for rows in projected.values() for v in rows)
        # Normalized copy of each history: do not include IDs, condition names or grading keys.
        control = original + [[kind, text] for kind, _, text in packet['turns']]
        clean = original + filtered
        cases = {}
        for task, question in packet['questions'].items():
            for arm, history in [('exposed',control), ('filtered',clean), ('recall',projected[task])]:
                cases[arm, key, task] = dict(history=history,question=question)
        if copies and role:
            entry = seed_prior(env, copies[0])
            assert copies[0] not in json.dumps(entry['evidence'])
            with env.store.connection() as db:
                card_models.configure(db, card_models.Configure(revision=card_models.settings(db)['revision'],
                                      roles=card_models.Pair(router=role, interpreter=role)))
                revision = card_models.settings(db)['revision']
            def judge():
                outcome = reconsider.run(env.store, env.key, entry['prior'],
                                  reconsider.Request(snapshot=entry['snapshot'],revision=revision))
                with env.store.connection() as db:
                    data = understanding.attach(db,library.snapshot(db))
                    assert len(data['sources']) == 5
                    return dict(verdict=outcome['verdict'], reading=reconsider.reviews(db,data)[0]['comparison']['reading'])
            review(key, judge)
        print(key, len(copies), 'echoes blocked;', len(retained), 'technical-turn hits;',
              'facts per question', list(map(len, projected.values())), flush=True)
        return cases
    finally:
        env.doCleanups()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    for key, packet in deck.packets():
        replay(key, packet)
