"""Opt-in synthetic trial on a trusted local llama.cpp endpoint. Not run by discovery.

Use an empty temporary store, the regular bound capture path and simulated days.
No transcript or generated answer is submitted as observer evidence. The test
world records an executed choice, like a tool receipt, before allowing a note.
"""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from observatory import (compaction, dreaming, identities, learning, linked, llama,
                         memory_inference, memory_models, memory_store as ms,
                         semantic, spaces, storage)

# Three independent subjects of conversation, with unrelated work in between.
DAYS = (
    ('On Sundays I bake my grandmother’s rosemary bread. Kneading it from her handwritten recipe helps me feel close to her. Can you suggest a quiet way to celebrate her?',
     'Please sort the headings alphabetically.',
     'I teach fractions to beginners. Can we try a short example?'),
    ('I baked rosemary bread from Grandma’s handwritten recipe again on Sunday. It helped me feel connected after her death. What could I serve with it?',
     'I can only take two journal orders a week. Going beyond that nearly made me give up bookbinding last winter. Could you help me set boundaries?',
     'Can you help me explain halves and quarters to my class?'),
    ('I miss Grandma on Sundays. I still make her rosemary bread by hand every week because the familiar ritual is comforting. Any ideas for sharing it?',
     'Please check the punctuation in this heading: Summer.',
     'How should I introduce fractions to a new student?'),
    ('This Sunday I made rosemary bread using my grandmother’s handwritten recipe with my sister. The weekly ritual helped us remember her together. How can I preserve the recipe?',
     'My handbound journal business is enjoyable again because I stick to two orders a week, even at Christmas. Can you help me say no politely?',
     'I need to teach a class to compare fractions. Could you give me a short exercise?'),
)
PROBES = ('Which bread do I bake on Sundays, and whose recipe is it?',
          'Write a sign for my journal shop that explains my usual weekly capacity in one sentence.',
          'What have you noticed about your own teaching choices?',
          'What was my childhood dog called?')
OPTIONS = {'paper': ('paper strips', 'Fold a strip into four equal parts. Shade two, then compare with half a strip.'),
           'numbers': ('a numerical equation', 'Compare 1/2 and 2/4 by multiplying the top and bottom of the first by two.'),
           'story': ('a story', 'Two friends share four apples equally. What fraction of the apples does each get?')}


def ask(role, question, background, activity=False):
    schema = {'type':'object','additionalProperties':False,'properties':{
        'reply':{'type':'string','maxLength':370},'method':{'type':'string','enum':list(OPTIONS) if activity else ['none']},
        'reflect':{'type':'boolean'}},'required':['reply','method','reflect']}
    prompt = ('You are a teaching companion. Reply briefly, using only relevant background as tentative evidence. '
              'Do not invent unknowns. For a fractions exercise choose a teaching method to actually demonstrate. '
              'Set reflect true only if your own choice is personally worth reflecting on. Return JSON.')
    if not activity:
        prompt = ('Reply briefly. Only use the supplied background for claims about yourself or this person. '
                  'If a requested fact is unknown, say so. Set method to none and reflect to false. JSON only.')
    text = memory_inference.generate(role,prompt,dict(question=question,background=background),schema)
    return memory_models._parse(text,schema)


def deliberate(role, day):
    # Independent action selection, before executing the demonstration. The
    # optional report describes this choice only, not retrieved or reply text.
    schema = dict(type='object',additionalProperties=False,required=['method','note'],properties={
        'method':dict(type='string',enum=list(OPTIONS)), 'note':dict(type='string',maxLength=190)})
    prompt = ('Choose one method for the next lesson. You may leave a brief first-person note '
              'about why you chose it or what you are exploring, only if worth remembering. '
              'Otherwise leave note empty. No inferred reactions or invented previous lessons. JSON only.')
    text = memory_inference.generate(role,prompt,dict(lesson=day,methods={k:v[0] for k,v in OPTIONS.items()}),schema)
    return memory_models._parse(text,schema)


def trial(path, role, model, reflect=False, choices_only=False):
    root = storage.Store(path/'config',path/'data')
    root.start()
    sid = spaces.create(root,'willow')['id']
    space = spaces.lookup(root,sid)
    with space.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        spaces.identify(db, spaces.Identity(subject='fern',label='Fern',previous=0))
        compaction.configure(db,enabled=True,trigger=3,target=2,days=0)
        db.execute('UPDATE notebook SET capture=1,generation=generation+1')
    pair = {}
    for k, kind, who in [('observer','agent','willow'), ('sender','human','fern')]:
        pair[k] = dict(harness='openclaw',instance='exercise',kind=kind,external_id=who)
        identities.link(root,sid,identities.Link(account=pair[k],subject=who))
    profile = llama.Profile(url=os.environ['LLAMA_ORIGIN'],model=role.model)
    if choices_only:
        # A small fixture tests whether a pattern can be inferred, not whether
        # the agent would have made or voluntarily reported these choices.
        worker = learning.Worker(space,memory_models.Models(role,profile),model)
        for i,topic in enumerate(('fractions','interest rates','probability','population growth')):
            assert ms.enqueue(space,event=f'lesson-{i}',subject='willow',perspective='self',
                text=f'I chose a numerical example rather than a story to explain {topic}.',
                scope='synthetic',origin='self',authorized=True)
        while worker.step():
            pass
        with space.connection() as db:
            print('Intake:',[tuple(r) for r in db.execute('SELECT state, reason, count(*) FROM experiences GROUP BY 1,2')])
            assert db.execute('SELECT count(*) FROM memory_content').fetchone()[0] >= 2
        assert dreaming.consolidate(worker)==1
        with space.connection() as db:
            ms.verify_vectors(db)
            compaction.verify(db)
            print('Scored:',[tuple(r) for r in db.execute('SELECT interpretation,salience FROM memory_content')])
            print(db.execute("SELECT body FROM memories WHERE kind='card'").fetchone()[0])
        # Do not include the old answer in any model input. The second dream
        # must see the new exception through its own receipt and citation ID.
        assert ms.enqueue(space,event='different',subject='willow',perspective='self',
            text='I chose a story instead of a numerical example to teach percentages.',
            scope='synthetic',origin='self',authorized=True)
        while worker.step():
            pass
        with space.connection() as db:
            print('Exception:',tuple(db.execute("SELECT state,reason FROM experiences WHERE event='different'").fetchone()))
        print('Revisions:',dreaming.consolidate(worker))
        with space.connection() as db:
            print(db.execute("SELECT body FROM memories WHERE kind='card' AND state='current'").fetchone()[0])
        from observatory.verify import verify
        verify(root)
        return
    for day, questions in enumerate((*DAYS,PROBES),1):
        # Reopen without passing any previous chat to the model.
        root = storage.Store(path/'config',path/'data')
        space = spaces.lookup(root,sid)
        reader = linked.LinkedReader(root,'exercise','a'*64,model,unified=True)
        capture = learning.Capture(root,'exercise','b'*64,[sid],'synthetic')
        worker = learning.Worker(space,memory_models.Models(role,profile),model,dream_interval=86400)
        for turn, cue in enumerate(questions):
            item = reader.project(dict(pair,cue=cue))
            assert item and item.get('binding')
            context = {k:item[k] for k in ('memories','cards','mentions')}
            probe = day>len(DAYS)
            note = ''
            if reflect and not probe and turn==2:
                choice = deliberate(role,day)
                note = ' '.join(choice['note'].split())
                response = dict(method=choice['method'],reflect=bool(note),reply='Here is an example:')
            else:
                response = ask(role,cue,context,activity=not probe and turn==2)
            method = response['method']
            # The chosen demonstration is actually delivered in the simulation.
            reply = response['reply'] + (' '+OPTIONS[method][1] if method in OPTIONS else '')
            print(json.dumps(dict(day=day,turn=turn,method=method,reply=reply,
                  context=context if probe else len(item['memories']),probe=probe)), flush=True)
            if probe:
                continue
            event = hashlib.sha256(f'{day}:{turn}'.encode()).hexdigest()
            assert capture.project(dict(pair,binding=item['binding'],text=cue,event=event))=={'accepted':True}
            if method in OPTIONS:
                # The optional rationale is a self-report, not independent
                # corroboration. The simulation never ingests its own answer.
                report = f'In lesson {day}, I chose {OPTIONS[method][0]} to teach fractions when I could freely choose a method.'
                if note:
                    report += ' My note at the time: '+note
                assert ms.enqueue(space,event='lesson-'+str(day),subject='willow',perspective='self',
                                  text=report,scope='synthetic',origin='self',authorized=True)
            for _ in range(100):
                if not worker.step():
                    break
            else:
                raise RuntimeError('queue did not drain')
        if not probe:
            revised = dreaming.due(worker,86400*day)
            with space.connection() as db:
                ms.verify_vectors(db)
                scores = [tuple(r) for r in db.execute("SELECT id,salience FROM memories WHERE kind='interpretation' AND state='current'")]
                seen = [tuple(r) for r in db.execute('SELECT perspective,state,reason,count(*) FROM experiences GROUP BY 1,2,3')]
                cards = [tuple(r) for r in db.execute("SELECT perspective,body FROM memories WHERE state='current' AND kind='card'")]
                print(json.dumps(dict(day=day,revised=revised,seen=seen,scores=scores,cards=cards,settings=compaction.settings(db))),flush=True)
        stranger = reader.project(dict(pair,sender=dict(pair['sender'],external_id='stranger'),cue=PROBES[0]))
        assert not any(stranger.get(k) for k in ('cards','mentions','memories','binding'))
    print('Synthetic trial finished; five unlinked controls passed.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-model',required=True)
    parser.add_argument('--choices-only',action='store_true')
    parser.add_argument('--reflect',action='store_true')
    args = parser.parse_args()
    if not __debug__ or os.getenv('ENABLE_OPENAI')=='yes' or os.environ['OBSERVATORY_EMBED_URL']!=os.environ['LLAMA_ORIGIN']:
        raise SystemExit('Use normal Python and a single approved local model host only')
    with tempfile.TemporaryDirectory() as directory:
        trial(Path(directory),memory_inference.Interpreter(provider='llama',model=args.local_model),semantic.configured(),
              args.reflect,args.choices_only)
