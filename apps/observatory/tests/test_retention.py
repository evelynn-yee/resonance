"""Reconsider what observations mean, without rewriting them or citing a card."""
import json
import struct
from unittest.mock import patch

from observatory import compaction, dreaming, learning, memory_store as ms, retention
from observatory.fields import FOUNDATIONS as FIELDS
from test_memory_first import DreamScript, Setup


class Reflection(Setup):
    def setUp(self):
        super().setUp()
        self.brain = DreamScript()
        self.worker = learning.Worker(self.store,self.brain,self.model)
        self.evidence = []
        self.scoring = []

        def reflect(kind, field, items, *, checkpoint):
            self.evidence.append((kind,field,[i.copy() for i in items]))
            for item in items:
                self.assertEqual(set(item),{'id','value','created'})
                self.assertNotIn('PRIVATE',item['value'])
                self.assertNotIn('Generalization',item['value'])
            if field == 'self_understanding':
                return 'Generalization: I often choose numbers.',[items[0]['id']]

        def score(target,neighbours,*,checkpoint):
            self.scoring.append((target['id'],[n['id'] for n in neighbours]))
            return 16, bool(neighbours)

        self.brain.interpret = lambda text,view: text.removeprefix('PRIVATE ')
        self.brain.reflect = reflect
        self.brain.score = score

    def seed(self):
        for i in range(4):
            self.put('n'+str(i),'PRIVATE numbers '+str(i),subject='kite',perspective='self',origin='self')
        self.put('report','PRIVATE numbers')
        self.put('bond','PRIVATE numbers',perspective='relationship',origin='self')
        self.put('held','PRIVATE unsure')
        while self.worker.step():
            pass
        with self.store.connection() as db:
            compaction.configure(db,enabled=True,trigger=5,target=3,days=0)

    def test_all_fields_even_on_replay_and_archived_inputs(self):
        self.seed()
        expected = [(k,f) for k,fields in FIELDS.items() for f in fields]
        self.assertEqual(dreaming.consolidate(self.worker),3)
        self.assertCountEqual([(k,f) for k,f,_ in self.evidence],expected)
        self.assertEqual([len(n) for _,n in self.scoring],[3,3,3,3,0,0])
        self.assertEqual(len(self.rows('SELECT memory FROM compact_members')),3)
        self.assertEqual(len(self.rows('SELECT * FROM memory_content WHERE salience=16')),6)
        self.scoring.clear()
        before,self.evidence = self.evidence,[]
        self.assertEqual(dreaming.consolidate(self.worker),0)
        self.assertEqual(self.evidence,before)
        self.assertFalse(self.scoring)
        with patch.object(retention,'REFRESH_EVERY',1):
            dreaming.consolidate(self.worker)
        self.assertEqual(len(self.scoring),6)
        ms.withdraw(self.store,'n2')  # not cited, but considered
        self.assertFalse(self.rows("SELECT 1 FROM memories WHERE kind='card' AND state='current' AND perspective='self'"))
        self.scoring.clear()
        dreaming.consolidate(self.worker)
        self.assertEqual(len(self.scoring),3)
        self.assertTrue(all(len(n)==2 for _,n in self.scoring))

    def test_reindex_reopens_archive_and_reassesses_without_losing_history(self):
        self.seed()
        dreaming.consolidate(self.worker)
        before = self.rows('SELECT * FROM memory_content ORDER BY created')
        with patch.object(self.model, 'embed', return_value=[]), self.assertRaises(ValueError):
            ms.reindex(self.store,self.model)
        self.assertEqual(len(self.rows('SELECT * FROM compact_members')),3)
        self.assertEqual(ms.reindex(self.store,self.model),9)
        self.assertEqual(before,self.rows('SELECT * FROM memory_content ORDER BY created'))
        self.assertFalse(self.rows('SELECT * FROM compact_members'))
        self.assertFalse(self.rows('SELECT * FROM relevance'))
        self.scoring.clear()
        self.assertEqual(dreaming.consolidate(self.worker),0)
        self.assertEqual(len(self.scoring),6)

    def test_reconsider_without_new_inputs(self):
        self.seed()
        dreaming.consolidate(self.worker)
        self.brain.reflect = lambda *args,**kwargs: None
        self.assertEqual(dreaming.consolidate(self.worker),1)
        body, = self.rows("SELECT body FROM memories WHERE perspective='self' AND kind='card' AND state='current'")[0]
        self.assertIsNone(json.loads(body)['fields']['self_understanding'])

    def test_rollback_invalid_score_or_foreign_reference(self):
        self.seed()
        for wrong in [(-1,False),(True,True),(101,True),(5,1)]:
            with patch.object(self.brain,'score',return_value=wrong), self.assertRaises(ValueError):
                dreaming.consolidate(self.worker)
        with patch.object(self.brain,'reflect',return_value=('pretend',[5])), self.assertRaises(ValueError):
            dreaming.consolidate(self.worker)
        self.assertFalse(self.rows('SELECT 1 FROM relevance'))
        self.assertFalse(self.rows('SELECT 1 FROM compact_members'))
        self.assertFalse(self.rows('SELECT 1 FROM memories WHERE salience!=50'))
        self.assertEqual(self.rows('SELECT last_success FROM reflection_clock'),[(0,)])

    def test_bounded_neighbour_candidates_include_older_and_newer(self):
        vectors = {i:('a','r',2,struct.pack('2f',1,0)) for i in range(1,1101)}
        for k, candidates in retention._windows(vectors):
            self.assertLessEqual(len(candidates),8*19)
            self.assertNotIn(k,candidates)
            self.assertTrue({1,1100} <= set(candidates)|{k})

    def test_score_cache_tracks_scorer_not_interpreter_or_secret(self):
        from pathlib import Path
        from observatory import incremental, memory_worker, model_routes
        self.seed()
        folder = Path(self.folder.name) / 'test-roles'
        folder.mkdir(mode=0o700)

        def bind(area, model='llama/fixture', key='invented', **options):
            path = folder / ('model-'+area)
            path.write_text(f'{model}\n{key}-{area}\n'+json.dumps(options)+'\n')
            path.chmod(0o600)
        for area in model_routes.AREAS:
            bind(area)

        def rescore(revision='r1'):
            brain = memory_worker.routed_models(model_routes.Routes(folder, allow_openai=True),
                                                policy=incremental.Policy(revision, 2, 100))
            worker = learning.Worker(self.store,brain,self.model)
            with self.store.connection() as db, patch.object(brain,'score',return_value=(40,False)) as score:
                items = dreaming._snapshot(db)['kite','self']
                decisions = list(retention.plan(db,worker,'kite','self',items,lambda:None,False))
                retention.apply(db,decisions)
                db.commit()
                return score.call_count
        self.assertEqual(rescore(),4)
        self.assertEqual(rescore(),0)
        bind('interpretation','openai/different',revision='new-intake')
        bind('salience',key='rotated',temperature=0,timeout=100,tokens=1024,context=16384)
        self.assertEqual(rescore(),0)
        bind('salience','llama/new')
        self.assertEqual(rescore(),4)
        bind('salience','openai/new')
        self.assertEqual(rescore(),4)
        options = {}
        for name, value in [('tokens',256),('context',4096),('temperature',.1),('top_p',.5),
                            ('timeout',120),('reasoning_effort','low'),('revision','backend-2')]:
            options[name] = value
            bind('salience','openai/new',**options)
            self.assertEqual(rescore(),4,name)
            self.assertEqual(rescore(),0,name)
        self.assertEqual(rescore('r2'),4)
