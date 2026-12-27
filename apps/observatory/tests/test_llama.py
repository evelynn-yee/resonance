import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from observatory import llama as L
from observatory.fixtures import simulate
from observatory.policy import Candidate
from observatory.processor import Processor
from observatory.storage import Store


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.reply({'data':[{'id':'demo'}]})

    def reply(self, value):
        self.send_response(200)
        self.end_headers()
        try:
            self.wfile.write(json.dumps(value).encode())
        except OSError:
            pass

    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['content-length'])))
        self.server.calls.append(body)
        event=self.server.event
        if event=='reject':
            self.send_error(400)
            return
        if event=='close':
            return
        if event=='slow':
            time.sleep(.5)
        raw = {'bad':'{}','duplicate':simulate(1)[:-1]+',"E":3}'}.get(event,simulate(1))
        self.reply(dict(model='other' if event=='wrong' else 'demo',
                        choices=[dict(finish_reason='length' if event=='cut' else 'stop',
                                      message=dict(content=raw))]))


class Adapter(unittest.TestCase):
    def setUp(self):
        server = self.server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
        server.calls=[]
        server.event='normal'
        threading.Thread(target=server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.p=L.Profile(url='http://127.0.0.1:%s/v1'%server.server_port,model='demo')
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        self.store=Store(root/'config',root/'data')
        self.store.start()
        self.proc=Processor(self.store)
        self.item=L.Evidence(evidence='synthetic')

    def submit(self, p, n='1'):
        rev=L.snapshot(self.store,p)
        with self.store.connection() as db:
            db.execute("UPDATE runtime SET active=?,paused=NULL",(rev,))
        item=Candidate(scope='synthetic',authorized=True,veto=False,event_id='event',
                       candidate_id=n,case=None)
        return self.proc.submit(item,sample=self.item,revision=rev)

    def test_failures_go_to_review(self):
        for event,rule in [('reject','http-400'),('close','disconnected'),('slow','timeout'),
                           ('cut','incomplete-or-wrong-model'),('wrong','incomplete-or-wrong-model'),
                           ('bad','invalid-output'),('duplicate','invalid-output'),
                           ('budget','context-budget')]:
            with self.subTest(event):
                self.server.event=event
                job=self.submit(self.p.model_copy(update=dict(mode='gbnf',timeout=.15,
                                    context=512 if event=='budget' else 8192)),event)
                self.assertTrue(self.proc.process_one())
                j=self.proc.job(job)
                self.assertEqual((j['decision'],j['rule']),('REVIEW',rule))
                self.assertNotIn('record',j)
        self.assertEqual(len(self.server.calls),7)
        self.assertTrue(all('grammar' in c and 'response_format' not in c for c in self.server.calls))

    def test_probe_detects_ignored_constraint(self):
        self.assertEqual(L.discover(self.p),['demo'])
        for mode in ('schema','gbnf'):
            with self.assertRaisesRegex(L.Failure,'constraint-ignored'):
                L.probe(self.p.model_copy(update={'mode':mode}))

    def test_snapshot_and_minimal_evidence(self):
        j=self.submit(self.p)
        self.submit(self.p.model_copy(update=dict(mode='gbnf')),'2')
        self.assertTrue(self.proc.process_one())
        detail=self.proc.job(j)
        self.assertEqual(detail['decision'],'KEEP')
        self.assertEqual(detail['attempts'][0]['mode'],'schema')
        self.assertIsNotNone(detail['attempts'][0]['latency_ms'])
        body,=self.server.calls
        self.assertEqual(body['messages'],[dict(role='system',content=self.p.prompt),
                                           dict(role='user',content='synthetic')])
        self.assertIn('response_format',body)
        self.assertNotIn('grammar',body)

    def test_pause(self):
        self.server.event='close'
        self.submit(self.p)
        j=self.submit(self.p,'2')
        self.proc.process_one()
        self.assertFalse(self.proc.process_one())
        self.assertEqual(self.proc.job(j)['state'],'queued')

    def test_tamper(self):
        j=self.submit(self.p)
        next((self.store.config/'profiles').glob('*.json')).write_text('{}')
        self.proc.process_one()
        self.assertEqual(self.proc.job(j)['rule'],'revision-unavailable')
        self.assertFalse(self.server.calls)

    def test_public_evaluation_cases(self):
        from unittest.mock import patch
        from observatory.evaluate import cases, check, summarize
        with patch.object(L, 'generate', side_effect=[simulate(i) for i in range(1, 19)]):
            rows = [check(self.p, item) for item in cases()]
        self.assertEqual(summarize(rows)['matched'], 18)
        self.assertEqual(summarize(rows)['missed_challenges'], [])

    def test_blind_pass_transient(self):
        from unittest.mock import patch
        from observatory.evaluate import check, summarize
        with patch.object(L, 'generate',return_value=simulate(13)) as generate:
            row=check(self.p,('13','evidence alone','0000000','000','PASS'))
        generate.assert_called_once_with(self.p, 'evidence alone')
        self.assertEqual(row['flags'],'000')
        self.assertEqual(summarize([row])['matched'],1)
        self.assertNotIn('why',row)

    def test_blind_prior_and_recurrence_are_local(self):
        from unittest.mock import patch
        from observatory.evaluate import check
        for i,s,f,a in [('09','0002200','100','PROTECT'),('07','0000002','000','KEEP')]:
            with patch.object(L, 'generate',return_value=simulate(int(i))) as generate:
                row=check(self.p,(i,'observation',s,f,a))
            generate.assert_called_once_with(self.p,'observation')
            self.assertEqual(row['decision'],a)

    def test_no_unconstrained_schema_or_remote_reference(self):
        with self.assertRaises(ValueError):
            L.Profile(url=self.p.url,model='demo',output={'$ref':'https://example.org'})
        with self.assertRaises(ValueError):
            L.compatible(self.p.model_copy(update={'mapping':{'R':'other'}}))

    def test_pass_does_not_pause_live_queue(self):
        from unittest.mock import patch
        j=self.submit(self.p)
        k=self.submit(self.p,'second')
        with patch.object(L,'generate',side_effect=[simulate(13),simulate(1)]):
            self.assertTrue(self.proc.process_one())
            self.assertTrue(self.proc.process_one())
        self.assertEqual(self.proc.job(j)['decision'],'PASS')
        self.assertNotIn('record',self.proc.job(j))
        self.assertEqual(self.proc.job(k)['decision'],'KEEP')
