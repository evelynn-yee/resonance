import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import test_foundation
from test_llama import Handler
from observatory.fixtures import simulate


class MockModel(Handler):
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['content-length'])))
        schema=body.get('response_format',{}).get('json_schema',{}).get('schema',{})
        e=body['messages'][1]['content']
        if schema.get('required')==['test']:
            raw=json.dumps({'test':schema['properties']['test']['enum'][0]})
        elif body.get('grammar','').startswith('root ::= "probe'):
            raw=body['grammar'].split('"')[1]
        else:
            raw=simulate(15 if 'unclear' in e else 1)
        self.reply(dict(model='demo',choices=[dict(finish_reason='stop',message=dict(content=raw))]))


class Operator(unittest.TestCase):
    start=test_foundation.Foundation.start
    stop=test_foundation.Foundation.stop
    request=test_foundation.Foundation.request

    def setUp(self):
        test_foundation.Foundation.setUp(self)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),MockModel)
        threading.Thread(target=self.server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.p=dict(url='http://127.0.0.1:%s'%self.server.server_port,model='demo')
        self.body=dict(authorized=True,scope='synthetic',veto=False,event_id='synthetic',candidate_id='1',
                       sample=dict(evidence='synthetic test'))

    def post(self,path,body,code=200):
        return self.request('/api/v1/'+path,'POST',body,code)

    def wait(self,job):
        for _ in range(100):
            r=self.request('/api/v1/jobs/'+job)
            if r['state']=='done':
                return r
            time.sleep(.05)
        self.fail('job did not finish')

    def test_credentials(self):
        with self.assertRaises(HTTPError) as err:
            urlopen(self.url+'/')
        self.assertEqual(err.exception.code,401)
        self.post('activate',self.p)
        headers={'Authorization':'Bearer testing-credential-not-for-deployment',
                 'Content-Type':'application/json','X-Observatory':'1'}
        for path in ['status','workspace','profiles','activate','jobs']:
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(self.url+'/api/v1/'+path,headers=headers))
            self.assertEqual(err.exception.code,401)
        with urlopen(Request(self.url+'/api/v1/intake',json.dumps(self.body).encode(),headers)) as r:
            self.assertEqual(r.status,202)
        self.assertEqual(self.wait(self.post('intake',self.body,202)['id'])['decision'],'KEEP')

    def test_preview_and_rollback(self):
        self.p['prompt']='  Test prompt.\n'
        a=self.post('activate',self.p)['revision']
        self.assertEqual(self.request('/api/v1/profiles/'+a)['prompt'],self.p['prompt'])
        j=self.post('intake',self.body,202)['id']
        self.assertEqual(self.wait(j)['decision'],'KEEP')
        p=self.p|dict(threshold=3,name='Alternative',mode='gbnf')
        self.post('draft',p)
        preview=self.post('bench',dict(profile=p,compare=True,case=1))
        self.assertEqual([preview[x]['decision'] for x in ['draft','active']],['PASS','KEEP'])
        self.assertEqual(len(self.request('/api/v1/inbox')),1)
        b=self.post('activate',p)['revision']
        self.assertNotEqual(a,b)
        k=self.post('intake',self.body|dict(candidate_id='2'),202)['id']
        self.assertEqual(self.wait(k)['decision'],'PASS')
        self.assertEqual(self.post('rollback/'+a,{})['revision'],a)
        self.stop(self.proc)
        self.start()
        self.assertEqual(self.wait(j)['revision'],a)
        self.assertEqual(self.wait(k)['revision'],b)
        self.assertEqual(self.wait(k)['decision'],'PASS')
        ws=self.request('/api/v1/workspace')
        self.assertEqual(ws['active'],a)
        self.assertEqual(ws['draft']['name'],'Alternative')
        self.assertEqual(len(self.request('/api/v1/inbox?decision=KEEP&q=synthetic&revision='+a)),1)

    def test_review_and_retry(self):
        self.post('activate',self.p)
        self.post('queue/pause',{})
        self.post('intake',self.body,409)
        self.post('queue/resume',{})
        j=self.post('intake',self.body|dict(sample={'evidence':'unclear'}),202)['id']
        self.assertEqual(self.wait(j)['decision'],'REVIEW')
        k=self.post('retry/'+j,{},202)['id']
        self.assertEqual(self.wait(k)['links'],[dict(target=j,relation='retry')])
        r=dict(disposition='dismiss',note='No change.')
        self.post('review/'+j,r)
        self.post('review/'+j,r,409)
        self.assertEqual(self.wait(j)['decision'],'REVIEW')
        self.assertEqual(self.wait(j)['resolution']['note'],r['note'])
        self.assertEqual(len(self.request('/api/v1/inbox?decision=open')),1)

    def test_personal_scope(self):
        self.post('activate', self.p)
        item = dict(self.body, scope='personal', origin='user')
        self.post('intake', dict(item, authorized=False), 403)
        self.post('intake', dict(item, veto=True), 403)
        a = self.wait(self.post('intake', self.body, 202)['id'])
        b = self.wait(self.post('intake', item, 202)['id'])
        self.assertNotEqual(a['id'], b['id'])
        self.assertEqual(b['scope'], 'personal')
        inbox = {row['id']: row['scope'] for row in self.request('/api/v1/inbox')}
        self.assertEqual(inbox[b['id']], 'personal')
        self.assertEqual(inbox[a['id']], 'synthetic')
        # Neither an authorized personal sample nor a preset grants notebook access.
        self.assertEqual(self.request('/api/v1/spaces'), [])
        self.request('/api/v1/cards', code=404)
        self.post('intake', dict(item, candidate_id='cross', parent=a['id']), 409)
        review = dict(item, candidate_id='retry', sample={'evidence':'unclear'})
        j = self.wait(self.post('intake', review, 202)['id'])
        k = self.wait(self.post('retry/'+j['id'], {}, 202)['id'])
        self.assertEqual(k['scope'], 'personal')

    def test_reject(self):
        self.post('activate',self.p|dict(mapping={'R':'nonexistent'}),422)
        self.post('activate',self.p|dict(output={'type':'object'}),422)
        self.post('activate',self.p|dict(model='missing'),502)
        self.post('intake',self.body,409)
        rev=self.post('activate',self.p)['revision']
        self.post('intake',self.body|dict(scope='private'),422)
        self.post('intake',self.body|dict(veto=True),403)
        self.post('intake',self.body|dict(pin=True),422)
        (self.config/'profiles'/(rev+'.json')).write_text('{}')
        self.post('intake',self.body,409)
        self.assertTrue(self.request('/api/v1/workspace')['warnings'])
        self.assertFalse(self.request('/api/v1/inbox'))
        self.assertIn('/api/v1/intake',self.request('/openapi.json')['paths'])
