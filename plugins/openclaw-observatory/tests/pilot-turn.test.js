import test from 'node:test';
import assert from 'node:assert/strict';
import { pilotTurn } from './pilot-turn.js';

function client(user, messages) {
  let key;
  return async (method, params) => {
    if (method === 'users.self') return { profile: { id: user } };
    if (method === 'chat.send') {
      assert.equal(key, undefined);
      key = params.sessionKey;
      return { runId: 'one' };
    }
    assert.equal(method, 'chat.history');
    assert.equal(params.sessionKey, key);
    return { messages };
  };
}
const question = { role: 'user', content: 'Frogs?' };
const reply = { role: 'assistant', content: [{type:'text', text:'Green.'}] };

test('pilot: bind one fresh session and preserve segmented answers', async () => {
  const r = await pilotTurn(client('gateway-owner', [question, reply, reply]), 'Frogs?');
  assert.equal(r.answer, 'Green. Green.');
  assert.equal(r.runId, 'one');
});

test('pilot: refuse changed user content, mixed history or another account', async () => {
  await assert.rejects(pilotTurn(client('other', [question, reply]), 'Frogs?'));
  await assert.rejects(pilotTurn(client('gateway-owner', [question, reply]), 'Birds?'));
  await assert.rejects(pilotTurn(client('gateway-owner', [question, question, reply]), 'Frogs?'));
});
