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

    def test_web_only_default_needs_just_the_owner_password(self):
        from deploy import pilot
        for key in self.keys.iterdir():
            if key.name != 'web':
                key.unlink()
        jobs = pilot.plan({}, pilot.enabled({}), self.keys, self.root/'config', self.root/'data')
        self.assertEqual(set(jobs), {'web'})
        self.assertEqual(set(jobs['web'][0]), {'OBSERVATORY_CONFIG', 'OBSERVATORY_DATA', 'OBSERVATORY_PASSWORD'})

    def test_reader_only(self):
        for area in model_routes.AREAS[1:]:
            (self.keys/('model-'+area)).unlink()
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

    def test_worker_defaults_and_independent_overrides_without_schedule(self):
        opts = dict(PILOT_PROCESS='roles', PILOT_REFLECTION_LIMIT='')
        jobs = self.launch(**opts)
        self.assertEqual(self.load(jobs).revision, 'llama:revision-1')
        args = jobs['worker'][1]
        self.assertEqual(args[2:], ['run', '--model-keys', str(self.keys), '--dream-revision=notebook',
                                   '--full-every', '10', '--reflection-limit', '512'])
        opts.update(PILOT_FULL_EVERY='4', PILOT_DREAM_REVISION='r1', PILOT_SIMILARITY='.71',
                    PILOT_REFLECTION_LIMIT='7')
        args = self.launch(**opts)['worker'][1]
        self.assertEqual(args[5:], ['--dream-revision=r1', '--full-every', '4', '--reflection-limit', '7',
                                    '--similarity', '0.71'])
        args = self.launch(**opts, PILOT_DREAM_SECONDS='500')['worker'][1]
        self.assertEqual(args[args.index('--dream-seconds')+1], '500')
        for k,v in [('PILOT_DREAM_SECONDS','0'), ('PILOT_FULL_EVERY','1'), ('PILOT_DREAM_REVISION','x y'),
                    ('PILOT_REFLECTION_LIMIT','100001'), ('PILOT_SIMILARITY','nan'), ('PILOT_PROCESS','local')]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.launch(**(opts | {k:v}))

    def test_reader_ignores_unbound_environment(self):
        with patch.dict(os.environ, dict(OBSERVATORY_EMBED_URL='http://localhost',
                                         OBSERVATORY_EMBED_MODEL='not-authorized',
                                         LLAMA_KEY='not-authorized', LLAMA_KEY_ORIGIN='http://localhost'), clear=True):
            self.assertEqual(linked.cue_model(), (None, None))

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
