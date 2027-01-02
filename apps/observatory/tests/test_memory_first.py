import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from model_fixture import ScriptedRoutes
from observatory import incremental, llama, spaces, storage
from observatory import memory_store as ms


class Map:
    profile = SimpleNamespace(model='fixture-map')

    def embed(self, texts):
        return [[0., 1.] if 'stars' in text.lower() else [1., 0.] for text in texts]

    def query(self, cue, deadline):
        return self.embed([cue])[0]


class Setup(unittest.TestCase):
    def setUp(self):
        self.folder = tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = storage.Store(Path(tmp.name)/'cfg', Path(tmp.name)/'db')
        self.root.start()
        self.model = Map()
        self.store = self.space('kite')

    def space(self, agent):
        sid = spaces.create(self.root, agent)['id']
        store = spaces.lookup(self.root, sid)
        with store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='fern', label='Finch', previous=0))
        return store

    def put(self, event, text, **changes):
        return ms.enqueue(self.store, **(dict(event=event, subject='fern', scope='synthetic',
                          text=text, authorized=True, origin='user') | changes))

    def rows(self, query):
        with self.store.connection() as db:
            return [tuple(r) for r in db.execute(query)]


class Storage(Setup):
    def test_content_and_immutability(self):
        import sqlite3
        from observatory.learning import Worker
        self.put('one','brush')
        Worker(self.store, Script(), self.model).step()
        with self.store.connection() as db:
            row = db.execute('SELECT * FROM memory_content').fetchone()
            self.assertEqual(row.keys(), ['experience','interpretation','salience','created'])
            self.assertEqual(tuple(row)[:3], ('brush','Impression: brush',50))
            for sql in ("UPDATE experiences SET source='new'", "UPDATE memories SET body='new'",
                        "UPDATE memories SET created='new'", "UPDATE memories SET salience=101"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        ms.withdraw(self.store,'one')
        self.assertFalse(self.rows('SELECT * FROM memory_content'))

    def test_permission_and_replay(self):
        for change in [dict(authorized=False), dict(veto=True), dict(origin='assistant'), dict(origin='retrieval')]:
            self.assertFalse(self.put('a','hello', **change))
        self.assertTrue(self.put('a','first'))
        self.assertTrue(self.put('a','first'))
        self.assertFalse(self.put('a','modified'))
        with self.assertRaises(ValueError):
            self.put('x','hi', subject='kite')
        self.assertEqual(self.rows('SELECT source FROM experiences'), [('first',)])
        with self.space('owl').connection() as db:
            self.assertFalse(db.execute('SELECT * FROM experiences').fetchall())

    def test_invalidate(self):
        vec = ms.Vector.make(self.model, [1,0])
        self.put('a','one')
        self.put('b','two')
        with self.store.connection() as db:
            def add(kind, text, **kw):
                return ms.add(db,'fern','person',kind,text,vec,**kw)
            a, b = [add('interpretation', event, event=event) for event in ('a','b')]
            c = add('card',json.dumps({'fields':{'context':'paper'}}),sources=[a,b])
            self.assertEqual(len(vec.rank(db,[a,b,c])),3)
            with self.assertRaises(ValueError):
                add('understanding','echo',sources=[a,c])
            with self.assertRaises(ValueError):
                ms.Vector('new','new',(1,0)).rank(db,[a])
        self.assertEqual(ms.reindex(self.store, self.model), 3)
        self.put('c','correction',replaces='a')
        self.assertFalse(self.put('a','one'))
        self.assertEqual(self.rows('SELECT memory FROM memory_vectors'), [(b,)])
        self.assertEqual(self.rows("SELECT body FROM memories WHERE state='current'"), [('b',)])
        ms.withdraw(self.store,'b')
        self.assertFalse(self.rows('SELECT * FROM memory_vectors'))


class Script(incremental.Models):
    def __init__(self):
        profile = llama.Profile(url='http://localhost', model='fixture')
        routes = ScriptedRoutes(profile, 'llama/fixture', None, None)
        super().__init__(routes.roles['interpretation'], profile, routes=routes)
        self.trace = []

    def build_card(self, kind, items, prior, checkpoint, *, recovered):
        # Test double for one journal + foundation publication, without inference.
        from observatory.fields import FOUNDATIONS
        fields, citations = dict.fromkeys(FOUNDATIONS[kind]), {}
        for field in fields:
            checkpoint()
            answer = self.reflect(kind, field, list(items.values()), checkpoint=checkpoint)
            if answer is not None:
                text, refs = answer
                if not refs or not set(refs) <= items.keys():
                    raise ValueError('Invalid fixture citation')
                fields[field], citations[field] = ms.check_text(text), refs
        return json.dumps(dict(fields=fields, citations=citations, inputs=list(items), journal=[], themes={}),
                          ensure_ascii=False, sort_keys=True, separators=(',', ':'))

    def interpret(self, text, perspective):
        self.trace.append(('read',text,perspective))
        return 'Impression: ' + text

    def assess(self, text, interpretation):
        self.trace.append(('assess', text, interpretation))
        return 'review' if 'unsure' in text else 'keep'

    def score(self, target, neighbours, *, checkpoint):
        checkpoint()
        return 50, False


class Learning(Setup):
    def setUp(self):
        super().setUp()
        from observatory.learning import Worker
        self.brain = Script()
        self.worker = Worker(self.store, self.brain, self.model)

    def drain(self):
        for _ in range(100):
            if not self.worker.step():
                return
        self.fail('Worker failed to drain')

    def test_order_exclusions_and_supersession(self):
        for t in ['pots','stars','coding','skip','unsure','maps']:
            self.put(t,t)
        self.drain()
        self.assertEqual(self.brain.trace[:2],[('read','pots','person'),('assess','pots','Impression: pots')])
        self.assertEqual(len(self.brain.trace),12)
        self.assertEqual(self.rows("SELECT count(*) FROM memory_content"),[(5,)])
        self.assertEqual(self.rows("SELECT source FROM experiences WHERE state='review'"),[('unsure',)])
        self.assertEqual(self.rows("SELECT source FROM experiences WHERE event='skip'"),[('skip',)])
        self.assertEqual(len(self.rows('SELECT * FROM memory_vectors')), 5)

    def test_failures_hold_and_retry(self):
        self.put('one','first')
        with patch.object(self.model,'embed',side_effect=TimeoutError('no leaked text')):
            self.drain()
        self.assertEqual(self.rows('SELECT state,attempts,reason FROM experiences'),[('review',3,'TimeoutError')])
        self.assertFalse(self.rows('SELECT * FROM memories'))

    def test_withdraw_mid_model(self):
        self.put('one','first')
        self.drain()
        self.put('two','second')
        with patch.object(self.brain,'assess', side_effect=lambda *a: ms.withdraw(self.store,'two') or 'keep'):
            self.drain()
        self.assertEqual(self.rows('SELECT event FROM memories'),[('one',)])


class Ingress(Setup):
    def test_separate_socket(self):
        from observatory import identities, learning, linked, private_reader
        from fastapi.testclient import TestClient
        sid = spaces.registry(self.root)[0]['id']
        sender = dict(harness='openclaw',instance='test',kind='human',external_id='reader')
        observer = dict(sender,kind='agent',external_id='pilot')
        for local,account in [('kite',observer),('fern',sender)]:
            identities.link(self.root,sid,identities.Link(subject=local,account=account))
        with self.store.connection() as db:
            db.execute('UPDATE notebook SET capture=1')
        reader = linked.LinkedReader(self.root, 'test', 'a'*64, unified=True)
        binding = reader.project(dict(observer=observer, sender=sender, cue='paper birds'))['binding']
        grant = learning.Capture(self.root,'test','b'*64,[sid],'synthetic')
        path = '/local/v1/observe'
        with TestClient(private_reader.private_reader(grant,path,16384)) as app:
            def submit(key='b', **changes):
                q = dict(observer=observer,sender=sender,binding=binding,text='I collect paper birds.',event='a'*64)
                return app.post(path,json=q|changes,headers={'Authorization':'Bearer '+key*64})
            self.assertEqual(submit('a').status_code,403)
            self.assertEqual(submit(sender=dict(sender,external_id='someone')).status_code,403)
            self.assertEqual(submit(assistant=True).status_code,403)
            self.assertTrue(submit().json()['accepted'])
            self.assertTrue(submit().json()['accepted'])
            self.assertFalse(submit(text='changed').json()['accepted'])
            self.assertEqual(self.rows('SELECT state FROM experiences'), [('pending',)])
            self.assertFalse(self.rows('SELECT * FROM memories'))
            with self.root.connection() as db:
                self.assertFalse(db.execute('SELECT * FROM experiences').fetchall())


class Recall(Setup):
    def setUp(self):
        super().setUp()
        from observatory import identities, learning, linked
        sid = spaces.registry(self.root)[0]['id']
        self.sender = dict(harness='openclaw',instance='test',kind='human',external_id='reader')
        self.observer = dict(self.sender,kind='agent',external_id='pilot')
        for local,account in [('kite',self.observer),('fern',self.sender)]:
            identities.link(self.root,sid,identities.Link(subject=local,account=account))
        self.worker = learning.Worker(self.store,DreamScript(),self.model)
        self.reader = linked.LinkedReader(self.root,'test','a'*64,self.model, unified=True)
        self.put('a','clay')
        self.put('b','pottery')
        while self.worker.step():
            pass

    def read(self, cue='ceramics', **kw):
        return self.reader.project(dict(observer=self.observer,sender=self.sender,cue=cue)|kw)

    def test_before_cards(self):
        with patch.object(self.model,'query',wraps=self.model.query) as spy:
            reply = self.read()
            self.assertIsNone(reply['cards'])
            self.assertEqual([m['kind'] for m in reply['memories']],['interpretation','interpretation'])
            spy.assert_called_once()
        self.assertFalse(self.read('stars')['memories'])
        self.assertFalse(self.read(sender=dict(self.sender,external_id='not-me'))['memories'])
        self.assertFalse(self.read('Observatory · echo'))
        ms.withdraw(self.store,'a')
        self.assertEqual(len(self.read()['memories']),1)

    def test_mentions_and_timeout(self):
        from observatory import dreaming
        with self.store.connection() as db:
            for subject, label in [('lark','Paper Kite'),('moon','Paper')]:
                spaces.identify(db,spaces.Identity(subject=subject,label=label,previous=0,aliases=['Star']))
        self.put('lark','violet',subject='lark')
        self.put('moon','indigo stars',subject='moon')
        while self.worker.step():
            pass
        dreaming.consolidate(self.worker)
        with patch.object(self.model,'query',side_effect=TimeoutError):
            response = self.read('clay',mentionCue='Do you know Paper Kite?')
            self.assertIn('pottery', response['cards']['person']['preferences'][0]['tentative'])
            self.assertEqual([x['label'] for x in response['mentions']],['Paper Kite'])
            self.assertIn('violet', json.dumps(response['mentions']))
            self.assertNotIn('indigo', json.dumps(response))
            self.assertEqual(len(response['memories']),1)
            self.assertFalse(self.read('Star')['mentions'])
            self.assertFalse(self.read('ceramics')['memories'])
        # A unique vector hit must not resolve an ambiguous alias or redirect
        # an explicit question about the speaker or observer to someone else.
        self.assertEqual([m['label'] for m in self.read('Who likes stars?')['mentions']], ['Paper'])
        for cue in ('Who is Star? Stars?', 'Who is Finch? Stars?', 'Who is Kite? Stars?'):
            self.assertFalse(self.read(cue)['mentions'], cue)
        self.assertFalse(self.read('Who likes stars?', mentionCue='Ask Star')['mentions'])
        self.assertFalse(self.read('Who is Star?', mentionCue='Ask Paper Kite')['mentions'])
        current = self.read('Who is Paper?', mentionCue='Ask Paper Kite')
        self.assertEqual([m['label'] for m in current['mentions']], ['Paper'])
        self.assertFalse(self.read('Who likes violet?')['mentions'])  # tied with the speaker

    def test_labeled_memory_includes_full_utf8_body(self):
        text = '🌙' * 200
        self.put('max', text, perspective='relationship', origin='self')
        with patch.object(self.worker.models, 'interpret', return_value=text):
            while self.worker.step():
                pass
        value = 'Your side of this relationship: ' + text
        self.assertIn(dict(kind='interpretation',value=value), self.read()['memories'])
        self.assertLessEqual(len(value.encode()), 900)


class DreamScript(Script):
    def reflect(self, kind, field, items, *, checkpoint):
        checkpoint()
        self.trace.append(('reflect',kind,field))
        name = {'person':'preferences','relationship':'closeness','soul':'self_understanding'}[kind]
        if field == name:
            item = items[-1]
            return item['value'], [item['id']]


class Dream(Setup):
    def setUp(self):
        super().setUp()
        from observatory import learning
        self.worker = learning.Worker(self.store,DreamScript(),self.model,dream_interval=30)
        self.put('a','clay')
        self.put('b','coding')
        self.put('c','I am curious about clocks',subject='kite',perspective='self',origin='self')
        self.put('d','I can share a draft',perspective='relationship',origin='self')
        while self.worker.step():
            pass

    def test_schedule_unknown_and_revisions(self):
        from observatory import dreaming
        self.assertEqual(dreaming.due(self.worker,100),3)
        self.assertEqual(dreaming.due(self.worker,101),0)
        self.assertEqual(dreaming.due(self.worker,131),0)
        cards = {k:json.loads(v) for k,v in self.rows("SELECT perspective,body FROM memories WHERE kind='card'")}
        self.assertIsNone(cards['relationship']['fields']['understanding'])
        self.assertIn('curious',cards['self']['fields']['self_understanding'])
        self.assertIn('coding',cards['person']['fields']['preferences'])
        self.assertEqual(len(cards['person']['inputs']),2)
        self.assertEqual(len(cards['person']['citations']['preferences']),1)
        self.assertEqual(len(self.rows('SELECT * FROM memory_vectors')),7)
        self.put('f','new answer',replaces='b')
        self.assertEqual(len(self.rows("SELECT * FROM memories WHERE kind='card' AND state='current'")),2)
        self.assertEqual(dreaming.due(self.worker,170),0)
        while self.worker.step():
            pass
        self.assertEqual(dreaming.due(self.worker,170),1)
        self.assertEqual(len(self.rows("SELECT * FROM memories WHERE kind='card'")),4)

    def test_no_stale_commit(self):
        from observatory import dreaming
        def change(*args, **kwargs):
            ms.withdraw(self.store,'a')
        with patch.object(self.worker.models,'reflect',side_effect=change):
            with self.assertRaisesRegex(ValueError,'Sources changed'):
                dreaming.consolidate(self.worker)
        self.assertFalse(self.rows("SELECT * FROM memories WHERE kind='card'"))
        self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'),[(0,)])

    def test_unknown_and_empty(self):
        from observatory import dreaming
        with patch.object(self.worker.models,'reflect',return_value=None):
            self.assertEqual(dreaming.consolidate(self.worker),3)
        for body, in self.rows("SELECT body FROM memories WHERE kind='card'"):
            self.assertTrue(all(v is None for v in json.loads(body)['fields'].values()))


class Schedule(Setup):
    def test_real_worker_and_clock_restart(self):
        import threading
        import time
        from observatory import learning, dreaming
        self.put('a','clay')
        self.put('b','coding')
        worker = learning.Worker(self.store,DreamScript(),self.model,dream_interval=1)
        stop = threading.Event()
        thread = threading.Thread(target=worker.run,args=(stop,),kwargs={'poll':.04},daemon=True)
        thread.start()
        try:
            until = time.monotonic()+5
            while time.monotonic()<until and not self.rows("SELECT id FROM memories WHERE kind='card'"):
                time.sleep(.04)
            self.assertEqual(len(self.rows("SELECT id FROM memories WHERE kind='card'")),1)
        finally:
            stop.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        last = self.rows('SELECT last_success FROM reflection_clock')[0][0]
        reopened = spaces.lookup(self.root,spaces.registry(self.root)[0]['id'])
        again = learning.Worker(reopened,DreamScript(),self.model,dream_interval=300)
        self.assertEqual(dreaming.due(again,last+90),0)
        self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'), [(last,)])
        self.assertEqual(again.models.trace,[])


class Lifecycle(Setup):
    def test_two_observers_blind_recall_revision_and_restart(self):
        from observatory import dreaming, identities, learning, linked, verify
        reader = linked.LinkedReader(self.root,'demo','e'*64,self.model,unified=True)
        pair = {}
        sender = dict(kind='human',harness='openclaw',instance='demo',external_id='contact')
        for agent, store, marker in [('kite',self.store,'saffron'),('owl',self.space('owl'),'violet')]:
            with store.connection() as db:
                sid = db.execute('SELECT id FROM steward').fetchone()[0]
            observer = dict(sender,kind='agent',external_id=agent)
            pair[agent] = dict(observer=observer,sender=sender,cue='What helps me learn new things?')
            for account, who in [(observer,agent),(sender,'fern')]:
                identities.link(self.root,sid,identities.Link(subject=who,account=account))
            grant = learning.Capture(self.root,'demo','d'*64,[sid],'synthetic')
            with store.connection() as db:
                db.execute('UPDATE notebook SET capture=1')
            for char,text in [('a','tried clay'),('b','tried coding')]:
                binding = reader.project(pair[agent])['binding']
                self.assertTrue(grant.project(dict(observer=observer,sender=sender,event=char*64,binding=binding,
                                                   text=marker+' '+text))['accepted'])
            worker = learning.Worker(store,DreamScript(),self.model)
            while worker.step():
                pass
            with store.connection() as db:
                self.assertEqual(len(ms.active(db,'fern','person')),2)
            blind = reader.project(pair[agent])
            self.assertIsNone(blind['cards'])
            self.assertIn(marker,json.dumps(blind['memories']))
            self.assertEqual(dreaming.consolidate(worker),1)
        verify.verify(self.root)
        for agent,expected,banned in [('kite','saffron','violet'),('owl','violet','saffron')]:
            result = reader.project(pair[agent])
            self.assertIn(expected,json.dumps(result))
            self.assertNotIn(banned,json.dumps(result))
            self.assertTrue(result['cards']['person']['preferences'])
            self.assertEqual(len(result['memories']),1)  # other observation is on the card
            self.assertIn('clay',json.dumps(result['memories']))
        self.put('c','corrected: use cheap materials',replaces='a'*64)
        self.assertNotIn('tried clay',json.dumps(reader.project(pair['kite'])))
        self.assertIn('tried clay',json.dumps(reader.project(pair['owl'])))
        self.assertIsNone(reader.project(pair['kite'])['cards'])
        with self.assertRaisesRegex(ValueError,'separate spaces'):
            self.put('mixed','not permitted',scope='personal')
        worker = learning.Worker(self.store,DreamScript(),self.model)
        while worker.step():
            pass
        dreaming.consolidate(worker)
        self.assertIn('cheap materials',json.dumps(reader.project(pair['kite'])))
        self.assertNotIn('cheap materials',json.dumps(reader.project(pair['owl'])))
        self.assertFalse(self.rows('PRAGMA foreign_key_check'))

    def test_who_search_is_unique_and_never_changes_pair(self):
        from observatory import dreaming, identities, learning, linked
        sid = spaces.registry(self.root)[0]['id']
        sender = dict(kind='human',harness='openclaw',instance='demo',external_id='contact')
        observer = dict(sender,kind='agent',external_id='kite')
        for account, who in [(observer,'kite'),(sender,'fern')]:
            identities.link(self.root,sid,identities.Link(subject=who,account=account))
        reader = linked.LinkedReader(self.root,'demo','e'*64,self.model,unified=True)
        worker = learning.Worker(self.store,DreamScript(),self.model)
        for who in ('lark','moth'):
            with self.store.connection() as db:
                spaces.identify(db,spaces.Identity(subject=who,label=who.title(),previous=0))
            self.put(who,'likes stars',subject=who)
            while worker.step():
                pass
            dreaming.consolidate(worker)
            result = reader.project(dict(observer=observer,sender=sender,cue='Who likes stars?'))
            self.assertEqual([m['label'] for m in result['mentions']],['Lark'] if who=='lark' else [])
            self.assertEqual(result['scope']['sender'],sender)
            self.assertFalse(result['memories'])
            self.assertIsNone(result['cards'])
