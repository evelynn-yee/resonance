// Caller owns an authenticated, disposable WebChat connection. One fresh
// session per authorized prompt. Never enumerate or subscribe to other chats.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';

function text(m) {
  return typeof m.content === 'string' ? m.content : m.content.filter(c => c.type === 'text').map(c => c.text).join('');
}

export async function pilotTurn(rpc, message, agent = 'rook') {
  assert.equal((await rpc('users.self')).profile.id, 'gateway-owner');
  assert.match(agent, /^[a-z0-9_-]{1,64}$/);
  const sessionKey = `agent:${agent}:dashboard:${randomUUID()}`;
  const { runId } = await rpc('chat.send', { sessionKey, message, idempotencyKey: randomUUID() });
  assert.ok(runId);
  let confirmed = false;
  for (let i = 0; i < 68; i++) {
    await sleep(250);
    let messages;
    try { ({ messages } = await rpc('chat.history', { sessionKey })); }
    catch (err) {
      if (err.code === 'UNAVAILABLE' || /SessionMutationFactsUnavailable|Session access facts/.test(err.message)) continue;
      throw err;
    }
    if (!messages.length) continue;
    assert.equal(messages[0].role, 'user');
    assert.equal(text(messages[0]), message);
    confirmed = true;
    if (messages.length === 1) continue;
    assert.ok(messages.slice(1).every(m => m.role === 'assistant'));
    const answer = messages.slice(1).map(text).join(' ');
    if (answer.trim()) return { sessionKey, runId, answer };
  }
  // No reply is NOT evidence of successful completion. Require a separate
  // recording of the provider's explicit silence before accepting this case.
  assert.ok(confirmed);
  return { sessionKey, runId, answer: null };
}
