import os
import unittest
from unittest.mock import patch
from observatory import card_models, llama, shadow


class ShadowTest(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost',model='mock')
        self.turn = dict(agent='a',sender='s',event='one',role='user',text='I like rain.',authorized=True,veto=False)

    def test_denied_and_repeated(self):
        with patch.dict(os.environ,LLAMA_ORIGIN=self.profile.url):
            s = shadow.Shadow(self.profile,'a','s',limit=1)
        with patch.object(llama,'score',side_effect=RuntimeError) as score:
            for change in [dict(veto=True), dict(authorized=False), dict(agent='b'), dict(sender='t'),
                           dict(role='assistant'),dict(text='Observatory · echo')]:
                self.assertFalse(s.observe(**(self.turn | change)))
            self.assertFalse(s.events)
            self.assertTrue(s.observe(**self.turn))
            self.assertFalse(s.observe(**self.turn))
            self.assertFalse(s.observe(**(self.turn|dict(event='two'))))
            self.assertEqual(s.finish()['one']['action'],'REVIEW')
            self.assertEqual(score.call_count,1)

    def test_no_implicit_endpoint(self):
        with patch.dict(os.environ,LLAMA_ORIGIN=''):
            with self.assertRaises(ValueError):
                shadow.Shadow(self.profile,'a','s')

    def test_proposal_is_only_a_report(self):
        with patch.dict(os.environ,LLAMA_ORIGIN=self.profile.url):
            s = shadow.Shadow(self.profile,'a','s')
        with patch.object(llama,'score',return_value=llama.Result(llama.Decision('KEEP','qualifying:V'),None,1)), \
                patch.object(card_models,'generate',return_value='{"route":"preferences"}'):
            self.assertTrue(s.observe(**self.turn))
            self.assertTrue(s.observe(**(self.turn | dict(event='two',text='Only when I ask.'))))
            items = s.finish()
            self.assertEqual(items['one']['proposal']['value'], self.turn['text'])
            self.assertEqual(items['two']['action'], 'REVIEW')
            self.assertIsNone(items['two']['proposal'])
            self.assertFalse(s.observe(**(self.turn | dict(event='three'))))

    def test_no_disguised_rewrite(self):
        with patch.object(card_models, 'generate',return_value='{"route":"preferences","value":"rain"}'):
            with self.assertRaises(ValueError):
                shadow.classify(None, 'I dislike rain.')
