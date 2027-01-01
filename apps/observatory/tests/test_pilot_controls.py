"""Follow the real supervisor plan into the reader. Never contact a provider."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilot_fixture import PilotIO, save
import test_unified_recall
from observatory import linked, model_routes, spaces


@unittest.skipUnless(Path('deploy/pilot.py').is_file(), 'development kit only')
class Controls(PilotIO, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.install('test')
        self.keys = self.root / 'keys'
        self.settings = dict(PILOT_READER='on', PILOT_SEMANTIC_RECALL='on', PILOT_INSTANCE='studio',
                             PILOT_SPACE='a'*32, PILOT_MODEL_NETWORK='internal', PILOT_EMBED_MS='70',
                             PILOT_EMBED_REVISION='revision-1', PILOT_REFLECTION_LIMIT='20')
        save(self.keys/'model-embedding','llama/search\ninvented-embedding')

    def launch(self, **opts):
        from deploy import pilot
        spec = self.settings | opts
        return pilot.plan(spec, pilot.enabled(spec), self.keys, self.root/'config', self.root/'data')

    def load(self, jobs):
        self.assertNotIn('invented-embedding', repr(jobs))
        self.assertNotIn('OBSERVATORY_CUE_KEYS', jobs['web'][0])
        with patch.dict(os.environ, jobs['reader'][0], clear=True):
            model, space = linked.cue_model()
        self.addCleanup(model.client.close)
        self.assertEqual(space,'a'*32)
        self.assertEqual(model.budget,.07)
        self.assertEqual(model.client.headers['Authorization'], 'Bearer invented-embedding')
        return model

    def test_reader_only(self):
        jobs = self.launch()
        self.assertEqual(set(jobs), {'web','reader'})
        self.assertEqual(self.load(jobs).revision, 'llama:revision-1')
        for k,v in [('PILOT_SPACE',''), ('PILOT_READER','off'), ('PILOT_EMBED_MS','0'),
                    ('PILOT_MODEL_NETWORK',''), ('PILOT_EMBED_MS','151'), ('PILOT_EMBED_REVISION','')]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.launch(**{k:v})
        save(self.keys/'model-embedding','llama/search\n'+self.token('writer'))
        with self.assertRaises(ValueError):
            self.launch()

    def test_explicit_cue_cloud_approval_even_with_cloud_worker(self):
        cloud = dict(PILOT_ALLOW_OPENAI='yes',PILOT_MODEL_NETWORK='external')
        save(self.keys/'model-embedding','openai/search\ninvented-embedding')
        with self.assertRaises(ValueError):
            self.launch(**cloud)
        self.assertEqual(self.load(self.launch(**cloud, PILOT_CUE_OPENAI='yes')).revision, 'openai:revision-1')
        for area in model_routes.AREAS[1:]:
            save(self.keys/('model-'+area),'openai/fixture\nkey-'+area)
        with self.assertRaises(ValueError):
            self.launch(**cloud, PILOT_PROCESS='roles')
        jobs = self.launch(**cloud, PILOT_PROCESS='roles', PILOT_CUE_OPENAI='yes')
        self.assertEqual(self.load(jobs).profile.model,'search')
        self.assertNotIn('OBSERVATORY_CUE_KEYS', jobs['worker'][0])
        self.assertNotIn('OBSERVATORY_CUE_KEYS', self.launch(**cloud, PILOT_PROCESS='roles',
                         PILOT_SEMANTIC_RECALL='off')['reader'][0])

    def test_legacy_and_incremental(self):
        opts = dict(PILOT_PROCESS='local', PILOT_EMBED_MODEL='search', PILOT_DREAM_SECONDS='500',
                    PILOT_FULL_EVERY='4', PILOT_DREAM_REVISION='r1', PILOT_INCREMENTAL='on', PILOT_SIMILARITY='.71')
        jobs = self.launch(**opts)
        self.assertEqual(self.load(jobs).revision, 'revision-1')
        args = jobs['worker'][1]
        for flag in ('--hybrid','--incremental','--dream-revision=r1','--full-every','4','--similarity','0.71'):
            self.assertIn(flag, args)
        for k,v in [('PILOT_DREAM_SECONDS',''),('PILOT_FULL_EVERY','1'), ('PILOT_DREAM_REVISION',''),
                    ('PILOT_EMBED_MODEL','different'),('PILOT_SIMILARITY','nan'),('PILOT_INCREMENTAL','off')]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.launch(**(opts | {k:v}))

    def test_unrelated_space_never_sends_cue(self):
        test = test_unified_recall.Unified(); self.addCleanup(test.doCleanups); test.setUp()
        query = dict(test.pair, cue='Does anyone make origami?')
        embedder = Mock(); embedder.query.return_value = None
        test.reader.semantic = embedder
        test.reader.semantic_space = '0'*32
        self.assertIsNotNone(test.reader.project(query))
        embedder.query.assert_not_called()
        test.reader.semantic_space = spaces.registry(test.root)[0]['id']
        test.reader.project(query)
        embedder.query.assert_called_once()
