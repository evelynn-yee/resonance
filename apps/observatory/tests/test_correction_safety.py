"""Synthetic counterexamples: no network, private records or provider inference."""
import unittest
from unittest.mock import patch

import test_episodes
import test_search
from episode_cases import EDIT
from observatory import corrections, dreaming, memory_models as mm, memory_store as ms, verify
from test_linked import LinkedSetup
from test_memory_models import item


class Chronology(unittest.TestCase):
    def setUp(self):
        self.model = object.__new__(mm.Models)
        self.model.reviewer = self.model.fit_reviewer = None
        self.model._budget = lambda prompt: 8192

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
                result = self.model._review('interaction', dict(value=claim,citations=refs),
                                            readings, readings, False, None)
                self.assertEqual(result, (claim,refs) if accepted else None)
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
            for index, names in enumerate([('observations','observed_patterns','interaction'),
                                           ('preferences','likes','comfort')]):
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
