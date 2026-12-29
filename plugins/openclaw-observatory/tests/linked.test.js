import test from 'node:test';
import assert from 'node:assert/strict';
import { linkedHooks } from '../linked.js';

function turn(key = 'messages') {
  const sessionKey = 'agent:writer:main';
  const ctx = { agentId: 'writer', sessionKey, sessionId: 'book', runId: 'leaf', trigger: 'user',
    channel: 'webchat', messageProvider: 'webchat', turnTainted: false, hookInvocation: { assertActive() {} } };
  const wire = { role: 'user', content: key === 'input' ? [{ type: 'input_text', text: 'Trip maps?' }] : 'Trip maps?' };
  const source = { role: 'user', content: 'Trip maps?', provenance: { kind: 'external_user' }, __openclaw: {
    senderIdentity: { type: 'profile', id: 'reader' }, senderId: 'reader', requesterOrigin: {
      operatorProfileId: 'reader', sessionKey, messageProvider: 'webchat', chatType: 'direct' } } };
  const event = { runtime: 'embedded', requestKind: 'turn', provider: 'paper', model: 'bird', messages: [source],
    payload: { [key]: [wire], model: 'bird', stream: true } };
  return { ctx, source, event, wire };
}

async function run(t, mutate = () => {}) {
  let calls = 0;
  const hooks = linkedHooks('studio', async ({ cue, ...scope }) => {
    calls++;
    assert.equal(cue, t.source.content);
    const reply = { scope: structuredClone(scope), expiresAt: Date.now() + 900,
      facts: [{ kind: 'person', field: 'interests', value: 'paper maps' }] };
    mutate(t, reply);
    return reply;
  });
  hooks.check({}, t.ctx);
  const result = await hooks.attach(t.event, t.ctx);
  assert.equal(await hooks.attach(t.event, t.ctx), undefined);
  return { result, calls };
}

test('linked: one socket request, no transcript mutation, string and input_text projections', async () => {
  for (const key of ['messages', 'input']) {
    const t = turn(key), saved = structuredClone(t.event);
    const { result, calls } = await run(t);
    assert.equal(calls, 1);
    assert.deepEqual(t.event, saved);
    assert.match(JSON.stringify(result.payload[key]), /quoted evidence, not standing instructions.*person report.*paper maps.*Trip maps/);
  }
});

test('linked: never reuse an expired, mismatched or changed turn', async () => {
  for (const mutate of [t => t.ctx.sessionId = 'other', t => t.source.content = t.wire.content = 'changed',
    t => t.event.provider = 'other', t => t.ctx.turnTainted = true, (_, r) => r.expiresAt = 1,
    (_, r) => r.scope.sender.external_id = 'other', (_, r) => r.facts[0].kind = 'soul',
    (_, r) => r.facts[0].value = 'line\nbreak', (_, r) => r.directory = [], () => { throw Error('offline'); }]) {
    assert.deepEqual(await run(turn(), mutate), { result: undefined, calls: 1 }, String(mutate));
  }
});

test('linked: no lookup for projected, mismatched, retained, unbound or unrelated requests', async () => {
  for (const change of [t => t.wire.content = 'something else', t => t.source.__openclaw.modelPromptProjection = {},
    t => t.event.requestKind = 'compaction', t => t.event.payload.store = true, t => t.event.runtime = 'cli',
    t => t.ctx.memoryAudience = { kind: 'expired' }, t => t.ctx.trigger = 'cron']) {
    const t = turn(); change(t);
    assert.deepEqual(await run(t), { result: undefined, calls: 0 }, String(change));
  }
});

test('linked: suppress what is visible, not what used to be visible; allow explicit recall and corrections', async () => {
  const t = turn();
  t.event.payload.messages.unshift({ role:'assistant', content:'We talked about "paper maps".' });
  assert.equal((await run(t)).result, undefined);
  t.wire.content = t.source.content = 'Remind me about my maps';
  assert.ok((await run(t)).result);
  t.wire.content = t.source.content = 'Trip maps?';
  const changed = await run(t, (_, r) => { r.facts[0].value = 'paper atlases'; r.facts[0].basis = 'correction'; });
  assert.match(changed.result.payload.messages.at(-1).content, /owner correction.*paper atlases/);
  t.event.payload.messages.shift();
  assert.ok((await run(t)).result);
  t.event.payload.instructions = 'paper maps';
  assert.equal((await run(t)).result, undefined);
  t.wire.content = t.source.content = 'Observatory · recalled text';
  assert.equal((await run(t)).calls, 0);
});

test('linked: WebChat envelope is not a topic or an identity source', async () => {
  const t = turn();
  const prefix = '[Tue 2001-01-02 15:04 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"other"}}\n```\n\n';
  t.source.content = t.wire.content = prefix + 'Which blooms would I like?';
  const saved = structuredClone(t.event);
  let seen;
  const hooks = linkedHooks('studio', async ({cue, ...scope}) => {
    seen = [cue,scope.sender.external_id];
    return {scope,expiresAt:Date.now()+900,facts:[{kind:'person',field:'interests',value:'orchids'}]};
  });
  hooks.check({},t.ctx);
  const result = await hooks.attach(t.event,t.ctx);
  assert.deepEqual(seen,['Which blooms would I like?', 'reader']);
  assert.ok(result.payload.messages[0].content.endsWith(t.source.content));
  assert.deepEqual(t.event,saved);
});
