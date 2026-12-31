"""Offline tests of generation order and constraints; not claims about model quality."""
import json
import unittest
from unittest.mock import Mock, patch

from observatory import dreaming, incremental, llama, memory_inference as mi, memory_models as mm
from observatory.fields import FIELDS, REFLECTIVE


def passage(text, *refs):
    return dict(value=text, citations=list(refs))


class OpenReflection(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict('os.environ',clear=True,LLAMA_ORIGIN='http://localhost'))
        self.role = mi.Interpreter(provider='llama',model='writer')
        self.profile = llama.Profile(url='http://localhost',model='reviewer')
        self.send = Mock()
        self.model = mm.Models(self.role,self.profile,generate=self.send)
        self.items = [dict(id=1,value='I drew a tide chart.',created='2026-12-01')]

    def script(self,*replies):
        self.send.reset_mock()
        self.send.side_effect = [json.dumps(x) for x in replies]

    def test_classification_after_writing_and_no_field_backfill(self):
        text = 'I wonder now whether it was drawing or the tides that caught my interest.'
        for kind in ('soul','relationship'):
            field = 'open_questions' if kind=='soul' else 'comfort'
            self.script(dict(passages=[passage(text,1)]),dict(field=field),dict(verdict='reflection'))
            with patch.object(self.model,'reflect',return_value=None) as factual:
                body = json.loads(dreaming._fields(self.model,kind,{1:self.items[0]},lambda:None))
            self.assertEqual(body['citations'],{field:[1]})
            self.assertEqual(body['fields'][field],'Reflection: '+text)
            self.assertEqual([c.args[1] for c in factual.call_args_list],
                             [f for f in FIELDS[kind] if f not in REFLECTIVE[kind]])
            draft, file, audit = self.send.call_args_list
            self.assertEqual([c.args[0].model for c in (draft,file,audit)],['writer','reviewer','reviewer'])
            self.assertEqual(draft.args[2],{'items':[dict(id=1,value='I drew a tide chart.')]})
            self.assertIn(mm.OPEN_DRAFT,draft.args[1])
            self.assertNotIn('Question:',draft.args[1])
            self.assertNotIn('admiration',str(draft.args))
            self.assertEqual(file.args[2],dict(passage=text))
            self.assertEqual(set(file.args[3]['properties']['field']['enum']),REFLECTIVE[kind]|{'unfiled'})
            self.assertEqual(audit.args[2]['answer'],text)
            self.assertEqual(audit.args[2]['items'],draft.args[2]['items'])

    def test_no_pressure_to_fill_a_field(self):
        self.script(dict(passages=None))
        with patch.object(self.model,'reflect',return_value=None) as factual:
            body = json.loads(dreaming._fields(self.model,'soul',{1:self.items[0]},lambda:None))
            self.assertFalse(body['citations'])
            self.assertEqual(factual.call_count,3)
        self.send.assert_called_once()
        with self.assertRaises(ValueError):
            self.model.discover('person',self.items)
        self.script(dict(passages=[passage('Nothing to add.',1)]),dict(field='unfiled'))
        self.assertEqual(self.model.discover('soul',self.items),{})

    def test_unbounded_passage_count_including_late_discoveries(self):
        notes = [passage(text,1) for text in ('I noticed the lines.', 'I noticed the spacing.',
                 'I noticed the lettering.', 'I wonder how I chose the scale.')]
        self.script(dict(passages=notes), *[dict(field='unfiled') for _ in notes[:-1]],
                    dict(field='open_questions'), dict(verdict='reflection'))
        result = self.model.discover('soul', self.items)
        self.assertEqual(result, {'open_questions': ('Reflection: '+notes[-1]['value'],[1])})
        schema = self.send.call_args_list[0].args[3]['properties']['passages']
        array, = [x for x in schema['anyOf'] if x['type']=='array']
        self.assertNotIn('maxItems',array)
        self.assertEqual([c.args[2]['passage'] for c in self.send.call_args_list
                          if c.args[1].endswith(mm.CLASSIFY)], [n['value'] for n in notes])

    def test_no_duplicate_filing_or_rewriting(self):
        first = passage('What interested me about the drawing?',1)
        self.script(dict(passages=[first,first,passage('What was it about the tides?',1)]),
                    dict(field='open_questions'),dict(verdict='reflection'),dict(field='open_questions'))
        self.assertEqual(self.model.discover('soul',self.items),
                         {'open_questions':('Reflection: '+first['value'],[1])})
        self.assertEqual(self.send.call_count,4)

    def test_draft_and_filer_cannot_create_evidence_or_overwrite_limits(self):
        note = passage('A thought.',1)
        for invalid in [passage('Unsupported.',9),passage('Float.',1.0),passage('None.'),
                        passage('Repeated.',1,1),dict(note,field='likes'),passage(' ',1),
                        passage('x'*mm.PASSAGE_LIMIT,1)]:
            self.script(dict(passages=[note,invalid]))
            with self.assertRaises(ValueError):
                self.model.discover('soul',self.items)
            self.send.assert_called_once()
        for invalid in [dict(field='boundaries'),dict(field='likes'),dict(field='trust',value='Rewritten')]:
            self.script(dict(passages=[note]),invalid)
            with self.assertRaises(ValueError):
                self.model.discover('relationship',self.items)

    def test_review_uses_originals_and_other_readings_can_still_veto(self):
        self.items.append(dict(id=2,value='I asked someone else to draw it.',created='2026-12-02'))
        self.script(dict(passages=[passage('I usually draw the chart.',1)]),dict(field='observed_patterns'),
                    dict(events='single'),dict(verdict='supported'),dict(verdict='unsupported'))
        self.assertFalse(self.model.discover('soul',self.items))
        count,audit,veto = self.send.call_args_list[-3:]
        self.assertNotIn('answer',count.args[2])
        self.assertEqual(audit.args[2]['events'],'single')
        self.assertEqual(audit.args[2]['items'][0]['id'],1)
        self.assertEqual(veto.args[2]['items'][0]['id'],2)

    def test_limit_is_copied_from_original_never_rewritten_or_bypassed(self):
        grant = 'They gave permission to rewrite the last line.'
        revoked = 'They asked me never to rewrite their poetry, even the last line. Only ask questions.'
        items = {i:dict(self.items[0],id=i,value=v) for i,v in enumerate([grant,revoked],1)}
        for kind,field in [('person','preferences'),('relationship','boundaries')]:
            self.script(dict(restriction=2),dict(current=True))
            with patch.object(self.model,'discover',return_value={}), \
                 patch.object(self.model,'reflect',return_value=(grant,[1])):
                body = json.loads(dreaming._fields(self.model,kind,items,lambda:None))
            self.assertEqual(body['fields'][field],revoked)
            self.assertEqual(body['citations'],{field:[2]})
            self.assertNotIn(grant,str(body))
            self.assertEqual(self.send.call_args.args[2]['candidate'],revoked)
            self.assertEqual(len(self.send.call_args.args[2]['items']),2)
        self.script(dict(restriction=1))
        self.assertIsNone(self.model.current_limit(list(items.values())))
        self.script(dict(restriction=2),dict(current=False))
        with patch.object(self.model,'reflect',return_value=(grant,[1])):
            body = json.loads(dreaming._fields(self.model,'person',items,lambda:None))
        self.assertFalse(body['citations'])

    def test_later_reversal_cannot_be_hidden_by_reduction(self):
        items = [dict(self.items[0],id=i) for i in range(1,34)]
        items[0]['value'] = 'They asked me not to share the draft.'
        items[-1]['value'] = 'They later allowed sharing the draft.'
        self.script(dict(restriction=1))
        self.assertIsNone(self.model.current_limit(items))
        self.send.assert_called_once()
        items[-1]['value'] = 'The restriction is disputed.'
        self.script(dict(restriction=1),dict(current=True),dict(current=False))
        self.assertIsNone(self.model.current_limit(items))
        self.assertEqual(self.send.call_args.args[2]['items'],[dict(id=33,value=items[-1]['value'])])

    def test_blind_reductions_only_leaves_reused_and_preflight_matches(self):
        items = {i:dict(self.items[0],id=i) for i in range(1,34)}
        model = incremental.Models(self.role,self.profile,generate=self.send,
                                   policy=incremental.Policy('open',4,20))
        def answer(role,prompt,data,schema):
            self.assertNotIn('admiration',prompt)
            if 'items' in data:
                self.assertEqual(set(data),{'items'})
                self.assertIn(mm.OPEN_REDUCE,prompt)
                return json.dumps(passage('A chart.',data['items'][0]['id']))
            self.assertEqual(set(data),{'notes'})
            self.assertIn(mm.OPEN_DRAFT,prompt)
            return '{"passages":null}'
        self.send.side_effect = answer
        for hits in (0,2):
            with model.cycle('test'):
                model.select('observer')
                self.assertEqual(model.discover('soul',list(items.values())),{})
                self.assertEqual((model.hits,model.calls),(hits,3-hits))
        for limit, fails in [(7,True),(8,False)]:
            model = incremental.Models(self.role,self.profile,generate=self.send,
                                       policy=incremental.Policy('open',4,limit))
            with model.cycle('test'):
                decks = {('observer','self'):items}
                if fails:
                    with self.assertRaises(incremental.DreamBudgetExceeded):
                        model.preflight(decks,lambda:None)
                else:
                    model.preflight(decks,lambda:None)
