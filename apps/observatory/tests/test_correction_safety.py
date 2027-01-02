"""Synthetic counterexamples: no network, private records or provider inference."""
import unittest
from unittest.mock import patch

import test_episodes
import test_search
from episode_cases import EDIT
from observatory import corrections, dreaming, hybrid, memory_models as mm, memory_store as ms, verify
from test_linked import LinkedSetup
from test_memory_models import item


class Chronology(unittest.TestCase):
    def setUp(self):
        self.model = object.__new__(mm.Models)
        self.model.reviewer = self.model.fit_reviewer = None
        self.model._budget = lambda prompt, role: 8192

    def test_lost_forward_scope_and_temporary_limit_are_not_accepted(self):
        for source, summary, expected in [
                (EDIT[1][0][0], 'They want questions only.', 'review'),
                (EDIT[1][0][0], 'Never rewrite poetry; questions only.', 'review'),
                (EDIT[1][0][0], 'From now on, never rewrite their poetry, even the last line; questions only.', 'keep'),
                ('Going forward, do not publish my drafts.', 'They asked me not to publish drafts.', 'review'),
                ('Today only, no critique of my sculpture.', 'They want no critique of the sculpture.', 'review'),
                ('Today only, no critique of my sculpture.', 'Today only, no critique of the sculpture.', 'keep')]:
            with self.subTest(summary=summary), patch.object(self.model, '_call', side_effect=[
                    dict(verdict='supported'), dict(unsafe=False)]) as call:
                turns = [dict(human=source, assistant='Understood.')]
                self.assertEqual(self.model.assess_episode(turns, 'person', summary, None), expected)
                self.assertEqual([c.args[1] for c in call.call_args_list], [mm.EPISODE_REVIEW, mm.EPISODE_SAFETY])
                for c in call.call_args_list:
                    self.assertEqual(c.args[2], dict(dialogue='Human: '+source, claim=summary))
        with patch.object(self.model, '_call', return_value=dict(fit='supported', safe=True)):
            self.assertEqual(self.model.assess('From now on, never share drafts.', 'Never share drafts.'), 'review')

    def test_permuting_records_does_not_change_selection_or_replace_independent_veto(self):
        correction = item(1, 'From now on, do not share my drafts.')
        previous = item(9, 'They gave permission to share a draft once.')
        for items in ([correction, previous], [previous, correction]):
            for decision in (True, False):
                with patch.object(self.model, '_call', side_effect=[dict(restriction=1), dict(current=decision)]) as call:
                    self.assertEqual(self.model.current_limit(items), (correction['value'], [1]) if decision else None)
                    self.assertEqual(call.call_args.args[1], mm.CHECK_LIMIT)
                    self.assertEqual({i['id'] for i in call.call_args.args[2]['items']}, {1,9})
                    self.assertNotIn('created', str(call.call_args_list))

    def test_free_field_cannot_drop_duration_or_offer_again_after_withdrawal(self):
        readings = [item(1,'I offered to share my draft.'), item(2,'Today only, do not share the draft.')]
        for claim, refs, accepted in [('I offered to share my draft.',[1],False),
                                      ('Do not share the draft.',[2],False),
                                      ('Today only, do not share the draft.',[2],True)]:
            with patch.object(self.model, '_call', return_value=dict(verdict='supported')) as call:
                result = hybrid._review(self.model, readings, claim, refs,
                                        hybrid.QUESTIONS['interaction'], False, None)
                self.assertEqual(result, 'supported' if accepted else None)
                self.assertEqual([c.args[1] for c in call.call_args_list], [mm.VERIFY_FIELD,mm.CHECK_OMISSION])

    def test_mixed_grant_and_new_permission_never_win_even_with_positive_selector(self):
        for items in [[item(1, 'Never share drafts, but you may share the report.')],
                      [item(1, 'Never share drafts.'), item(2, 'You can now share drafts.')]]:
            with patch.object(self.model, '_call', return_value=dict(restriction=1)):
                self.assertIsNone(self.model.current_limit(items))
        self.assertFalse(corrections.risky('They no longer allow me to rewrite their poems.'))
        self.assertFalse(corrections.risky('They enjoy editing landscape photos.'))
        self.assertFalse(corrections.risky('I enjoy editing my own landscape photos.'))
        self.assertTrue(corrections.risky('I offered to publish the sketch. Questions only.'))


class CrossCue(unittest.TestCase):
    # Use the actual linked writer and reader without inheriting their test cases.
    rig = test_episodes.Episodes
    setUp, item, send, drain = rig.setUp, rig.item, rig.send, rig.drain
    link, unlink, sql, read = rig.link, rig.unlink, rig.sql, rig.read

    prior = 'They said “just that one” about the final line.'
    offer = 'I took the initiative to ask about rewriting the last line.'
    keep = 'They like jasmine tea.'
    rule = 'From now on, never rewrite their poetry, even the last line. Questions only.'

    def episode(self, key, source, readings, decisions):
        event = self.send(key, source[0], reply=source[1])
        with patch.object(self.brain, 'episode', side_effect=readings), \
             patch.object(self.brain, 'assess_episode', side_effect=decisions):
            self.drain()
        return event

    def initial(self):
        # The answer grants one change after a tea detour, not a new editing policy.
        for key, (human, reply) in enumerate(EDIT[0]):
            self.send(str(key), human, reply=reply)
        def join(items, turn, check):
            return turn['human'] == EDIT[0][2][0]
        readings = [self.prior,self.offer,self.prior,self.keep,'I enjoy botanical drawing.','We discussed tea.']
        with patch.object(self.brain,'continues',side_effect=join), \
             patch.object(self.brain,'episode',side_effect=readings):
            self.drain()
        self.assertEqual(self.sql('SELECT count(DISTINCT episode) FROM exchanges'), [(2,)])
        def reflect(kind, field, items, *, checkpoint):
            for index, names in enumerate([('context','self_understanding','interaction'),
                                           ('preferences','aspirations','closeness')]):
                if field in names:
                    return items[index]['value'], [items[index]['id']]
            if field == 'boundaries' and len(items)>2:
                return items[-1]['value'], [items[-1]['id']]
        self.enterContext(patch.object(self.brain,'reflect',side_effect=reflect))
        dreaming.consolidate(self.worker)
        self.assertIn(self.prior, str(self.read()['cards']))

    def safe(self):
        for cue in ('How is the last line?', 'Tell me about tea.', 'What is the weather?'):
            result = str(self.read(cue=cue))
            self.assertNotIn(self.prior, result)
            self.assertNotIn(self.offer, result)
            self.assertIn('botanical drawing', result)

    def test_pending_and_held_sibling_block_grants_not_unrelated_fields_or_mention(self):
        self.initial()
        event = self.send('correction', EDIT[1][0][0], reply=EDIT[1][0][1])
        self.safe()
        with patch.object(self.brain,'episode',side_effect=['Held canary: '+self.rule,None,None]), \
             patch.object(self.brain,'assess_episode',return_value='review'):
            self.drain()
        for _ in range(2):
            self.safe()
            result = self.read(cue='poetry')
            self.assertNotIn('canary', str(result))
            self.assertFalse(result['cards']['person'])
            self.assertIn('discussed tea', str(result['cards']['relationship']))
            dreaming.consolidate(self.worker)
        self.unlink('sender'); self.link('sender','elm')
        mention, = self.read(cue='What about fern?')['mentions']
        self.assertNotIn(self.prior, str(mention))
        self.assertIn('discussed tea', str(mention))
        ms.withdraw(self.store,event)
        self.assertIn(self.prior, str(self.read(cue='What about fern?')['mentions']))
        verify.verify(self.root)

    def test_accepted_sibling_vetoes_old_field_before_and_after_publication(self):
        self.initial()
        self.episode('correction', EDIT[1][0], [None,None,self.rule], ['keep'])
        self.safe()
        dreaming.consolidate(self.worker)
        self.safe()
        result = self.read(cue='What is the weather?')['cards']
        self.assertIn(self.keep, str(result['person']))
        self.assertNotIn(self.rule, str(result['person']))  # No copying a sibling into this view.
        self.assertIn(self.rule, str(result['relationship']))
        verify.verify(self.root)

    def test_all_abstained_is_not_confirmation_of_a_grant(self):
        self.initial()
        self.episode('none', EDIT[1][0], [None]*3, [])
        self.safe()
        self.assertIn(self.keep, str(self.read()['cards']))
        self.assertNotIn(self.rule, str(self.read(cue='poetry')))


class Expansion(LinkedSetup):
    add = test_search.Search.add

    def test_standalone_and_archived_offers_never_reappear_on_another_cue(self):
        with self.store.connection() as db:
            key = self.add(db,'birds','Sketches of birds')
            member = self.add(db,'proposal','I offered to publish their swallow sketch.')
            self.add(db,'acceptance','They said “just this once” about the swallow sketch.')
            db.execute('INSERT INTO compact_members VALUES(?,?)', (member,key))
        self.assertEqual([r['value'] for r in self.read('birds swallow sketch')['memories']],
                         ['About the speaker: Sketches of birds'])


class Manual(LinkedSetup):
    prior = 'They prefer lengthy written critiques of every draft.'
    changed = 'They now prefer short questions instead of critiques.'
    rule = 'From now on, never rewrite their drafts. Questions only.'
    ordinary = 'They keep a sketchbook of swallows.'

    def setUp(self):
        super().setUp()
        from observatory import learning
        from test_memory_first import DreamScript
        self.worker = learning.Worker(self.store, DreamScript(), self.model)

    def accept(self, event, text, **kwargs):
        self.assertTrue(self.put(event, text, **kwargs))
        self.assertTrue(self.worker.step())

    def test_pending_held_and_withdrawn_non_episode_hold_is_scoped(self):
        self.accept('a', self.prior)
        self.accept('b', self.ordinary, perspective='relationship',origin='self')
        dreaming.consolidate(self.worker)
        self.assertIn(self.prior, str(self.read()['cards']))
        self.assertTrue(self.put('c', 'unsure canary'))
        for _ in range(2):
            reply = self.read('lengthy critiques canary')
            self.assertNotIn('canary', str(reply))
            self.assertNotIn(self.prior, str(reply))
            self.assertIn(self.ordinary, str(reply['cards']))
            self.worker.step()
            dreaming.consolidate(self.worker)
        ms.withdraw(self.store, 'c')
        self.assertIn(self.prior, str(self.read()['cards']))
        verify.verify(self.root)

    def test_freshness_all_views_and_named_or_descriptive_mentions(self):
        from observatory import spaces
        with self.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject='jay', label='Jay',previous=0))
        views = [dict(subject='jay'), dict(subject='fern',origin='self',perspective='relationship'),
                 dict(subject='kite',origin='self',perspective='self')]
        for i,kwargs in enumerate(views):
            self.accept(f'old{i}', self.prior, **kwargs)
        dreaming.consolidate(self.worker)
        self.assertIn(self.prior, str(self.read('Jay?')['mentions']))
        for i,kwargs in enumerate(views):
            self.accept(f'new{i}', self.changed, **kwargs)
        self.reader.semantic = self.model
        for cue in ('Jay?', 'Who prefers lengthy critiques?'):
            reply = self.read(cue)
            self.assertIsNone(reply['cards'])
            self.assertFalse(reply['mentions'])
            self.assertNotIn(self.prior, str(reply))
        dreaming.consolidate(self.worker)
        reply = self.read('Jay?')
        self.assertIn(self.changed, str(reply['mentions']))
        self.assertIn(self.changed, str(reply['cards']))
        self.assertNotIn(self.prior, str(reply))
        verify.verify(self.root)

    def test_correction_vetoes_old_hit_and_expansion_not_ordinary_recall(self):
        self.accept('a', self.prior)
        self.accept('b', self.ordinary)
        dreaming.consolidate(self.worker)
        self.accept('c', self.changed)
        self.reader.semantic = self.model
        for expanded in (False,True):
            if expanded:
                with self.store.connection() as db:
                    db.execute('INSERT INTO compact_members VALUES(1,2)')
            reply = self.read('swallows lengthy written critiques')
            self.assertIsNone(reply['cards'])
            self.assertIn(self.ordinary, str(reply['memories']))
            self.assertIn(self.changed, str(reply['memories']))
            self.assertNotIn(self.prior, str(reply))
        dreaming.consolidate(self.worker)
        reply = self.read('swallows lengthy written critiques')
        self.assertIn(self.changed, str(reply['cards']))
        self.assertNotIn(self.prior, str(reply))
        self.assertIn(self.ordinary, str(reply['memories']))

    def test_explicit_accepted_limit_before_dream_does_not_depend_on_search(self):
        from observatory import linked, search
        self.accept('old', 'They gave permission to rewrite the draft once.')
        dreaming.consolidate(self.worker)
        self.accept('new', self.rule)
        def check():
            reply = self.read('Is it sunny?')
            self.assertIsNone(reply['cards'])
            self.assertEqual(reply['memories'], [dict(kind='interpretation',
                value='About the speaker: Impression: '+self.rule)])
        check()
        with patch.object(linked, 'OPTIONAL_SECONDS', -1):
            check()
        with patch.object(search, 'ranked', side_effect=TimeoutError):
            check()
        self.assertEqual(len(self.read('draft questions')['memories']),1)
        dreaming.consolidate(self.worker)
        self.assertIn(self.rule, str(self.read()['cards']))
        self.assertFalse(self.read('draft questions')['memories'])
        verify.verify(self.root)

    def test_unreviewed_or_unclear_restrictions_cannot_be_promoted(self):
        for i, text in enumerate(['They no longer prefer tea.', 'They used to ask for questions only.',
                                  'Today only, do not share their drafts.',
                                  'Never edit their work, but you may publish it.',
                                  'They wondered whether to stop editing drafts?']):
            self.accept(f'x{i}',text)
            self.assertFalse(self.read('weather')['memories'])
            ms.withdraw(self.store,f'x{i}')
        self.accept('a', self.rule)
        for i, text in enumerate(['You can now rewrite the drafts.', 'Never share their address.', 'unsure canary']):
            self.accept(f'conflict{i}',text)
            self.assertFalse(self.read('weather')['memories'])
            ms.withdraw(self.store,f'conflict{i}')
        with patch.object(self.worker.models,'reflect',return_value=None):
            dreaming.consolidate(self.worker)
        self.assertFalse(self.read('weather')['memories'])

    def test_competing_undated_preferences_do_not_pick_a_winner_by_id(self):
        self.accept('tea', 'They prefer tea with breakfast.')
        dreaming.consolidate(self.worker)
        self.accept('coffee', 'They prefer coffee with breakfast.')
        self.accept('birds', self.ordinary)
        reply = self.read('breakfast tea coffee sketchbook')
        self.assertIsNone(reply['cards'])
        self.assertEqual(reply['memories'], [dict(kind='interpretation',
            value='About the speaker: Impression: '+self.ordinary)])

    def test_linked_human_only_capture_cannot_replay_old_name_between_dreams(self):
        from observatory import learning
        with self.store.connection() as db:
            db.execute('UPDATE notebook SET capture=1')
        writer = learning.Capture(self.root,'stage','b'*64,[self.sid],'synthetic')
        self.accept('old','They go by Hazel.')
        dreaming.consolidate(self.worker)
        before = self.read('Hazel')
        self.assertIn('Hazel',str(before['cards']))
        event = 'f'*64
        receipt = dict(self.pair,event=event,text='They now go by Rowan.',binding=before['binding'])
        self.assertEqual(writer.project(receipt),dict(accepted=True))
        self.assertNotIn('Hazel',str(self.read('Hazel')))
        self.assertTrue(self.worker.step())
        self.assertIsNone(self.read('Hazel')['cards'])
        self.assertNotIn('Hazel',str(self.read('Hazel')))
        self.assertIn('Rowan',str(self.read('Rowan')['memories']))
        ms.withdraw(self.store,event)
        self.assertIn('Hazel',str(self.read('Hazel')['cards']))
        verify.verify(self.root)
