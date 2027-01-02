"""Offline tests of generation order and constraints; not claims about model quality."""
import json
import unittest
from unittest.mock import Mock

from model_fixture import models
from observatory import hybrid, incremental, llama, memory_models as mm
from observatory.fields import FOUNDATIONS


def passage(text, *refs):
    return dict(value=text, citations=list(refs))


class OpenReflection(unittest.TestCase):
    def setUp(self):
        self.profile = llama.Profile(url='http://localhost', model='reviewer')
        self.send = Mock()
        self.model = models(self.profile, 'llama/writer', generate=self.send)
        self.items = [dict(id=1, value='I drew a tide chart.', created='2026-12-01')]

    def script(self, *replies):
        self.send.reset_mock()
        self.send.side_effect = [json.dumps(x) for x in replies]

    def build(self, kind, items=None):
        deck = {i['id']: i for i in (self.items if items is None else items)}
        return json.loads(hybrid.build(self.model, kind, deck, {}, lambda: None))

    def test_journal_written_and_reviewed_before_foundation_and_theme_selection(self):
        text = 'I wonder now whether it was drawing or the tides that caught my interest.'
        for kind in ('soul', 'relationship'):
            self.script(dict(passages=[passage(text, 1)]), dict(verdict='reflection'),
                        dict.fromkeys(FOUNDATIONS[kind]), dict(groups=[dict(title='Tides', members=[1])]),
                        dict(selected=[1]), dict(verdict='supported'))
            body = self.build(kind)
            self.assertEqual(body['journal'], [dict(passage(text, 1), verdict='reflection')])
            self.assertEqual(body['citations'], {'theme_01': [1]})
            self.assertEqual(body['fields']['theme_01'], 'Reflection: Tides: ' + text)
            draft, audit, foundation, organize, select, title = self.send.call_args_list
            self.assertEqual(draft.args[2], {'items': [dict(id=1, value='I drew a tide chart.')]})
            self.assertIn(mm.OPEN_DRAFT, draft.args[1])
            self.assertNotIn('questions', str(draft.args[2]))
            self.assertEqual(audit.args[2]['answer'], text)
            self.assertEqual(audit.args[2]['items'], draft.args[2]['items'])
            self.assertEqual(tuple(foundation.args[2]['questions']), FOUNDATIONS[kind])
            self.assertNotIn(text, str(foundation.args[2]))
            self.assertEqual(organize.args[2], dict(entries=[dict(number=1, text=text)]))
            self.assertEqual(select.args[2]['candidates'][0]['text'], text)
            self.assertEqual(title.args[2]['answer'], 'Tides: ' + text)

    def test_no_pressure_to_fill_a_field(self):
        for kind in FOUNDATIONS:
            self.script(dict(passages=None), dict.fromkeys(FOUNDATIONS[kind]))
            body = self.build(kind)
            self.assertFalse(body['citations'])
            self.assertFalse(body['journal'])
            self.assertFalse(body['themes'])
            self.assertEqual(body['fields'], dict.fromkeys(FOUNDATIONS[kind]))
            self.assertEqual(self.send.call_count, 2)

    def test_unbounded_passage_count_including_late_discoveries(self):
        notes = [passage(text, 1) for text in ('I noticed the lines.', 'I noticed the spacing.',
                 'I noticed the lettering.', 'I wonder how I chose the scale.')]
        self.script(dict(passages=notes), *[dict(verdict='unsupported') for _ in notes[:-1]],
                    dict(verdict='reflection'), dict.fromkeys(FOUNDATIONS['soul']),
                    dict(groups=[dict(title='Scale', members=[1])]), dict(selected=[]))
        result = self.build('soul')
        self.assertEqual(result['journal'], [dict(notes[-1], verdict='reflection')])
        self.assertFalse(result['themes'])
        schema = self.send.call_args_list[0].args[3]['properties']['passages']
        array, = [x for x in schema['anyOf'] if x['type'] == 'array']
        self.assertNotIn('maxItems', array)
        self.assertEqual([c.args[2]['answer'] for c in self.send.call_args_list
                          if c.args[1].endswith(mm.VERIFY_INSIGHT)], [n['value'] for n in notes])

    def test_no_duplicate_review_or_rewriting(self):
        first = passage('What interested me about the drawing?', 1)
        duplicate = passage('What  interested me about the drawing?', 1)
        self.script(dict(passages=[first, duplicate]), dict(verdict='reflection'),
                    dict.fromkeys(FOUNDATIONS['soul']), dict(groups=[dict(title='Drawing', members=[1])]),
                    dict(selected=[]))
        self.assertEqual(self.build('soul')['journal'], [dict(first, verdict='reflection')])
        self.assertEqual(self.send.call_count, 5)

    def test_whole_draft_checked_before_review_and_organizer_cannot_rewrite(self):
        note = passage('A thought.', 1)
        for invalid in [passage('Unsupported.', 9), passage('Float.', 1.0), passage('None.'),
                        passage('Repeated.', 1, 1), dict(note, field='values'), passage(' ', 1),
                        passage('x' * mm.PASSAGE_LIMIT, 1)]:
            self.script(dict(passages=[note, invalid]))
            with self.assertRaises(ValueError):
                self.build('soul')
            self.send.assert_called_once()
        for invalid in [dict(title='New', members=[2]), dict(title='New', members=[1], value='Rewritten')]:
            self.script(dict(passages=[note]), dict(verdict='supported'),
                        dict.fromkeys(FOUNDATIONS['relationship']), dict(groups=[invalid]))
            with self.assertRaises(ValueError):
                self.build('relationship')

    def test_review_uses_originals_and_other_readings_can_still_veto(self):
        self.items.append(dict(id=2, value='I asked someone else to draw it.', created='2026-12-02'))
        self.script(dict(passages=[passage('I usually draw the chart.', 1)]), dict(verdict='supported'),
                    dict(verdict='unsupported'), dict.fromkeys(FOUNDATIONS['soul']))
        self.assertFalse(self.build('soul')['journal'])
        _, audit, veto, _ = self.send.call_args_list
        self.assertEqual(audit.args[2]['items'], [dict(id=1, value=self.items[0]['value'])])
        self.assertEqual(veto.args[2]['items'], [dict(id=2, value=self.items[1]['value'])])
        self.assertIn(mm.CHECK_OMISSION, veto.args[1])

    def test_limit_is_copied_from_original_never_rewritten_or_bypassed(self):
        grant = 'They gave permission to rewrite the last line.'
        revoked = 'They asked me never to rewrite their poetry, even the last line. Only ask questions.'
        items = [dict(self.items[0], id=i, value=v) for i, v in enumerate([grant, revoked], 1)]
        for kind in ('person', 'relationship'):
            questions = dict.fromkeys(f for f in FOUNDATIONS[kind] if f != 'boundaries')
            for current in (True, False):
                self.script(dict(passages=None), dict(restriction=2), dict(current=current), questions)
                body = self.build(kind, items)
                self.assertEqual(body['fields']['boundaries'], revoked if current else None)
                self.assertEqual(body['citations'], {'boundaries': [2]} if current else {})
                self.assertNotIn(grant, str(body))
                _, select, check, foundation = self.send.call_args_list
                self.assertEqual(check.args[2]['candidate'], revoked)
                self.assertEqual(check.args[2]['items'], select.args[2]['items'])
                self.assertEqual(len(check.args[2]['items']), 2)
                self.assertNotIn('boundaries', foundation.args[2]['questions'])
        self.script(dict(restriction=1))
        self.assertIsNone(self.model.current_limit(items))

    def test_two_batches_with_distinct_restrictions_do_not_imply_precedence(self):
        items = [dict(self.items[0], id=i) for i in range(1, mm.MAX_BATCH + 2)]
        items[0]['value'] = 'They asked me not to share the draft.'
        items[-1]['value'] = 'They asked me never to publish the drawing.'
        self.script(dict(restriction=1), dict(restriction=items[-1]['id']))
        self.assertIsNone(self.model.current_limit(items))
        self.assertEqual(self.send.call_count, 2)
        self.assertTrue(all(c.args[1].endswith(mm.SELECT_LIMIT) for c in self.send.call_args_list))

    def test_later_reversal_cannot_be_hidden_by_reduction(self):
        items = [dict(self.items[0], id=i) for i in range(1, 34)]
        items[0]['value'] = 'They asked me not to share the draft.'
        items[-1]['value'] = 'They later allowed sharing the draft.'
        self.script(dict(restriction=1))
        self.assertIsNone(self.model.current_limit(items))
        self.send.assert_called_once()
        items[-1]['value'] = 'The restriction is disputed.'
        self.script(dict(restriction=1), dict(current=True), dict(current=False))
        self.assertIsNone(self.model.current_limit(items))
        self.assertEqual(self.send.call_args.args[2]['items'], [dict(id=33, value=items[-1]['value'])])

    def test_blind_reductions_only_leaves_reused_and_preflight_matches(self):
        items = {i: dict(self.items[0], id=i) for i in range(1, 34)}
        decks = {('observer', 'self'): items}

        def answer(role, prompt, data, schema):
            if 'items' in data:
                if 'questions' in data:
                    self.assertIn(mm.REDUCE_FIELD, prompt)
                else:
                    self.assertEqual(set(data), {'items'})
                    self.assertIn(mm.OPEN_REDUCE, prompt)
                return json.dumps(passage('A chart.', data['items'][0]['id']))
            if 'questions' in data:
                self.assertIn(hybrid.BASIC, prompt)
                return json.dumps(dict.fromkeys(FOUNDATIONS['soul']))
            self.assertEqual(set(data), {'notes'})
            self.assertIn(mm.OPEN_DRAFT, prompt)
            return '{"passages":null}'

        self.model.routes.callback = answer
        for hits in (0, 4):
            with self.model.cycle('test'):
                self.model.preflight(decks, lambda: None)
                self.model.select('observer')
                self.assertFalse(self.build('soul', items.values())['journal'])
                self.assertEqual((self.model.hits, self.model.calls), (hits, 6 - hits))
        for limit, fails in [(3, True), (4, False)]:
            model = models(self.profile, policy=incremental.Policy('open', 4, limit))
            with model.cycle('test'):
                if fails:
                    with self.assertRaises(incremental.DreamBudgetExceeded):
                        model.preflight(decks, lambda: None)
                else:
                    model.preflight(decks, lambda: None)
