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

test('linked: interpretation is tentative, never a report or a mixed projection', async () => {
  const {result} = await run(turn(), (_, reply) => { reply.facts[0].basis = 'interpretation'; });
  const text = result.payload.messages[0].content;
  assert.match(text, /tentative interpretation.*not a fact.*hypothesis/s);
  assert.doesNotMatch(text, /person report|quoted evidence/);
  for (const change of [r => r.facts.push({...r.facts[0],basis:'correction'}), r => r.facts[0].mention = 'other']) {
    const mixed = await run(turn(), (_, reply) => { reply.facts[0].basis = 'interpretation'; change(reply); });
    assert.equal(mixed.result, undefined);
  }
});

function standing(t, change = () => {}) {
  const requests = [];
  const hooks = linkedHooks('studio', async pair => {
    requests.push(structuredClone(pair));
    const reply = { scope: structuredClone(pair), expiresAt: Date.now() + 900, cards: {
      soul: { values: ['Candor'], curiosities: ['The night sky'] },
      person: { interests: ['Pottery', 'Woodcuts'], context: [{ tentative: 'May be traveling.' }] },
      relationship: { comfort: ['I can disagree.'], atmosphere: [{ tentative: 'I may be more relaxed.' }] },
    } };
    change(reply, requests.length);
    return reply;
  }, { cards: true });
  hooks.check({}, t.ctx);
  return { requests, hooks, attach: () => hooks.attach(t.event, t.ctx) };
}

test('cards: complete current content regardless of cue, one pair and no text to the reader', async () => {
  for (const key of ['messages', 'input']) {
    const t = turn(key), before = structuredClone(t.event);
    const values = Array.from({ length: 9 }, (_, i) => `${i}: ${'紙'.repeat(600)} unless wet`);
    const { requests, attach } = standing(t, r => { r.cards.person.preferences = values; });
    const { payload } = await attach();
    assert.deepEqual(t.event, before);
    assert.deepEqual(Object.keys(requests[0]).sort(), ['observer','sender']);
    const content = payload[key][0].content;
    const msg = typeof content === 'string' ? content : content[0].text;
    assert.ok(msg.endsWith('\n\nTrip maps?'));
    const cards = JSON.parse(msg.split('\n')[1]);
    assert.deepEqual(cards.person.preferences, values);
    assert.deepEqual(cards.soul.values, ['Candor']);
    assert.deepEqual(cards.relationship.atmosphere, [{tentative:'I may be more relaxed.'}]);
    assert.deepEqual(cards.person.interests, ['Pottery', 'Woodcuts']);
    assert.ok(!msg.includes('reader') && !msg.includes('writer'));
  }
});

test('cards: metadata, stale scope, extra cards, partial and oversized sets fail closed', async () => {
  for (const change of [r => r.cards.soul.history = ['old'], r => r.cards.person.evidence = ['private'],
    r => r.cards.relationship.turning_point = ['old'], r => r.cards.person.interests = [{ citations: [3] }],
    r => r.cards.relationship.atmosphere = ['not tentative'], r => r.cards.person.notes = ['private'],
    r => r.cards.soul.values = ['a\nb'], r => delete r.cards.relationship, r => r.cards.another = {},
    r => r.cards.soul.values = Array(90).fill('z'.repeat(800)), r => r.cards = null, r => r.facts = [],
    r => r.cards = {soul:{},person:{},relationship:{}}, r => r.scope.sender.external_id = 'other',
    r => r.expiresAt = 1, () => { throw Error('offline'); }]) {
    assert.equal(await standing(turn(), change).attach(), undefined, String(change));
  }
});

test('cards: re-read on a tool continuation, never edit tool output, clean up at agent_end', async () => {
  for (const key of ['messages','input']) {
    const t = turn(key);
    const { hooks, attach, requests } = standing(t, (r, n) => { if (n > 1) r.cards.soul.values = ['Revised']; });
    assert.match(JSON.stringify(await attach()), /Candor/);
    t.event.messages.push({role:'assistant'}, {role:'toolResult',content:'tool value'});
    const tail = key === 'messages' ? [{role:'assistant'}, {role:'tool',content:'tool value'}] :
      [{type:'function_call'}, {type:'function_call_output', output:'tool value'}];
    t.event.payload[key].push(...tail);
    const before = structuredClone(t.event);
    const { payload } = await attach();
    assert.deepEqual(payload[key].slice(1), tail);
    assert.match(JSON.stringify(payload[key][0]), /Revised/);
    assert.doesNotMatch(JSON.stringify(payload), /Candor/);
    assert.deepEqual(t.event, before);
    hooks.end({}, t.ctx);
    assert.equal(await attach(), undefined);
    assert.equal(requests.length, 2);
  }
});

test('cards: retries cannot switch agent, partner, turn, provider or message', async () => {
  for (const change of [t => t.ctx.agentId = 'sender', t => t.event.provider = 'other', t => t.event.model = 'other',
    t => t.ctx.sessionId = 'other', t => t.event.requestKind = 'compaction', t => t.ctx.turnTainted = true,
    t => t.wire.content = t.source.content = 'other', t => t.event.requestKind = 'side_question',
    t => t.event.payload.previous_response_id = 'prior', t => t.event.payload.store = true,
    t => t.event.payload.messages.push({role:'tool',content:'unmatched'}), t => {
      const m = t.source.__openclaw;
      m.senderIdentity.id = m.senderId = m.requesterOrigin.operatorProfileId = 'guest';
    }]) {
    const t = turn(), { attach, requests } = standing(t);
    assert.ok(await attach());
    change(t);
    assert.equal(await attach(), undefined);
    assert.equal(requests.length, 1);
  }
});

function unified(t, change = () => {}, options = {}) {
  const reads = [], writes = [];
  const hooks = linkedHooks('studio', async request => {
    reads.push(structuredClone(request));
    const { observer, sender } = structuredClone(request);
    const scope = { observer, sender };
    const r = { scope, expiresAt: Date.now() + 900,
      cards: { soul: { likes: ['Woodcuts'] }, person: { preferences: [{ tentative: 'Quiet evenings' }] }, relationship: {} },
      memories: [{ kind: 'interpretation', value: 'Perhaps enjoys paper planes' },
        { kind: 'understanding', value: 'May like clear skies' }],
      mentions: [{ label: 'Kit', person: { interests: ['Stamps'] },
        relationship: { enduring: [{ tentative: 'I can be open with Kit' }] } }],
    };
    change(r, reads.length);
    return r;
  }, { unified: true, capture: true, observe: data => writes.push(data), ...options });
  const check = () => hooks.check({}, t.ctx);
  check();
  return { reads, writes, check, attach: () => hooks.attach(t.event, t.ctx),
    end: (extra = {}) => hooks.end({ success: true, messages: [...t.event.messages, { role: 'assistant', content: 'Answer' }], ...extra }, t.ctx) };
}

test('unified: standing content plus distinct tentative context; original cue even on tool continuations', async () => {
  for (const key of ['messages', 'input']) {
    const t = turn(key);
    const prior = { role: 'assistant', content: 'I remember your quiet evenings and PAPER   PLANES.' };
    t.event.payload[key].unshift(prior);
    t.event.messages.unshift(prior);
    const { attach, reads, writes, end } = unified(t, (r, n) => {
      r.memories.push({ kind: 'understanding', value: 'Ｗoodcuts' }, { kind: 'interpretation', value: 'quiet  evenings' });
      r.mentions[0].person.interests.push('paper planes', 'May like clear skies', 'stamps');
      r.mentions.push({ label: 'Nell', person: {}, relationship: { trust: ['<A & B>'] } });
      if (n === 2) r.cards.soul.likes = ['Fresh revision'];
    });
    const before = structuredClone(t.event);
    const first = (await attach()).payload[key];
    const value = m => typeof m.content === 'string' ? m.content : m.content[0].text;
    const firstText = value(first[1]);
    assert.equal(firstText.split('May like clear skies').length, 2);
    assert.equal(firstText.split(/stamps/iu).length, 2);
    assert.match(firstText, /Woodcuts.*Quiet evenings.*interpretation.*understanding.*Kit.*I can be open with Kit.*Nell.*\\u003cA & B\\u003e/s);
    assert.doesNotMatch(firstText, /Ｗoodcuts|quiet  evenings|"paper planes"|<A & B>/);
    assert.ok(firstText.endsWith('\n\nTrip maps?'));
    assert.deepEqual(t.event, before);
    assert.deepEqual(writes, []);
    const tools = key === 'messages' ? [{ role: 'assistant' }, { role: 'tool', content: 'May like clear skies' }] :
      [{ type: 'function_call' }, { type: 'function_call_output', output: 'May like clear skies' }];
    t.event.messages.push({ role: 'assistant' }, { role: 'toolResult', content: 'May like clear skies' });
    t.event.payload[key].push(...tools);
    const saved = structuredClone(t.event);
    const next = (await attach()).payload[key];
    assert.match(value(next[1]), /Fresh revision/);
    assert.doesNotMatch(value(next[1]), /May like clear skies/);
    assert.deepEqual(next.slice(2), tools);
    assert.deepEqual(t.event, saved);
    assert.equal(reads.length, 2);
    assert.deepEqual(Object.keys(reads[0]).sort(), ['cue', 'observer', 'sender']);
    assert.equal(reads[0].cue, 'Trip maps?');
    assert.deepEqual(reads[0], reads[1]);
    await end(); await end();
    assert.equal(writes.length, 1);
    assert.equal(writes[0].text, 'Trip maps?');
    assert.match(writes[0].event, /^[a-f0-9]{64}$/);
    assert.deepEqual(Object.keys(writes[0]).sort(), ['event', 'observer', 'sender', 'text']);
  }
});

test('unified: exact version and schema, UTF-8 bounds, no unlinked or expired content', async () => {
  for (const change of [r => r.extra = 1, r => delete r.mentions, r => delete r.memories, r => r.cards = {},
    r => r.cards.soul.notes = ['unknown'], r => r.scope.sender.external_id = 'other', r => r.expiresAt = 1,
    r => r.memories[0].value = '紙'.repeat(267), r => r.memories[0].kind = 'fact', r => r.memories[0].id = 3,
    r => r.memories[0].value = 'a\nb', r => r.memories = Array(5).fill(r.memories[0]),
    r => r.mentions = Array(3).fill(r.mentions[0]), r => r.mentions[0].soul = {}, r => r.mentions[0].label = '',
    r => r.mentions[0].relationship.enduring = ['not tentative'], r => r.mentions[0].person.trust = ['extra'],
    r => r.mentions[0].person = null, r => delete r.mentions[0].relationship,
    r => r.mentions[0].person.interests = Array(83).fill('a'.repeat(800))]) {
    assert.equal(await unified(turn(), change).attach(), undefined, String(change));
  }
  const valid = await unified(turn(), r => {
    r.memories = [{ kind: 'understanding', value: '紙'.repeat(266) + 'ab' }];
    r.mentions = [{ label: 'Kit', person: {}, relationship: {} }];
  }).attach();
  assert.match(valid.payload.messages[0].content, /紙{266}ab/);
  assert.doesNotMatch(valid.payload.messages[0].content, /Kit/);
});

test('unified: optional budget drops whole mentions, never clips or removes standing cards', async () => {
  const t = turn();
  t.event.payload.instructions = 'Woodcuts. Quiet evenings. May like clear skies.';
  const { attach } = unified(t, r => {
    r.mentions[0].person.preferences = Array.from({ length: 9 }, (_, i) => '紙'.repeat(500) + i);
    r.cards.person.context = Array.from({ length: 18 }, (_, i) => '鉛'.repeat(800 - 3) + '-' + i);
  });
  const value = (await attach()).payload.messages[0].content;
  assert.match(value, /Woodcuts.*Quiet evenings.*鉛-17.*Perhaps enjoys paper planes/s);
  assert.doesNotMatch(value, /紙|Kit|May like clear skies/);
  assert.ok(Buffer.byteLength(value) < 65536);
});

test('unified: skip invalid outward requests; never capture failed, changed, derived or ambiguous turns', async () => {
  for (const change of [t => t.event.payload.store = true, t => t.ctx.trigger = 'cron', t => t.ctx.turnTainted = true,
    t => t.ctx.channel = 'other', t => t.source.__openclaw.modelPromptProjection = {}, t => t.event.requestKind = 'compaction',
    t => t.source.provenance.kind = 'internal_system', t => t.wire.content = 'different',
    t => t.source.content = t.wire.content = 'Observatory · current cards']) {
    const t = turn(); change(t);
    const scenario = unified(t);
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.deepEqual([scenario.reads, scenario.writes], [[], []], String(change));
  }
  for (const change of [t => t.ctx.sessionId = 'other', t => t.ctx.channel = 'other', t => t.ctx.turnTainted = true,
    t => t.source.content += ' changed', t => t.source.provenance.kind = 'internal_system',
    t => t.source.__openclaw.modelPromptProjection = {}, t => t.source.__openclaw.senderId = 'guest',
    t => t.event.messages.push({ role: 'user', content: 'Another user' })]) {
    const t = turn(), scenario = unified(t);
    assert.ok(await scenario.attach());
    change(t); await scenario.end();
    assert.deepEqual(scenario.writes, [], String(change));
  }
  for (const extra of [{ success: false }, { success: undefined }, { error: 'failure' }, { aborted: true }, { messages: [] }]) {
    const scenario = unified(turn());
    await scenario.attach(); await scenario.end(extra); await scenario.end();
    assert.deepEqual(scenario.writes, []);
  }
  for (const change of [t => t.ctx.channelContext = { sender: { isBot: true } },
    t => t.source.content = t.wire.content = '🪶'.repeat(801),
    t => t.source.content = t.wire.content = 'Context ⟦openclaw:ctx⟧',
    t => t.source.provenance.sourceChannel = 'other', t => {
      t.source.provenance = t.ctx.inputProvenance = { kind: 'inter_session', sourceTool: 'sessions_send', sourceSessionKey: 'agent:peer:main' };
    }]) {
    const t = turn(); change(t);
    const scenario = unified(t);
    assert.ok(await scenario.attach()); await scenario.end();
    assert.deepEqual(scenario.writes, [], String(change));
  }
});

test('unified: independently capture only raw current source even on miss, timeout or stale response', async () => {
  const events = [];
  for (const change of [r => Object.assign(r, { cards: null, memories: [], mentions: [] }),
    () => { throw Error('unavailable'); }, r => r.expiresAt = 0]) {
    const t = turn();
    const raw = '  I like paper birds.  ';
    t.wire.content = t.source.content = '[Tue 2001-01-02 15:04 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"id":"other"}\n```\n\n' + raw;
    const scenario = unified(t, change);
    for (let i = 0; i < 2; i++) {
      scenario.check(); assert.equal(await scenario.attach(), undefined); await scenario.end();
    }
    assert.equal(scenario.writes.length, 1);
    const { cue, ...pair } = scenario.reads[0];
    assert.equal(cue, raw.trim());
    const { event, text, ...actual } = scenario.writes[0];
    assert.equal(text, raw);
    assert.deepEqual(actual, pair);
    events.push(event);
    t.ctx.sessionId = 'new-book'; scenario.check(); await scenario.attach(); await scenario.end();
    assert.notEqual(scenario.writes[1].event, event);
  }
  assert.equal(new Set(events).size, 1);
});

test('unified: pre-dream linked partners can receive optional context without standing cards', async () => {
  for (const keep of ['both', 'memories', 'mentions', 'none']) {
    const scenario = unified(turn(), r => {
      r.cards = null;
      if (keep === 'none' || keep === 'mentions') r.memories = [];
      if (keep === 'none' || keep === 'memories') r.mentions = [];
    });
    const result = await scenario.attach();
    if (keep === 'none') { assert.equal(result, undefined); continue; }
    const content = result.payload.messages[0].content;
    assert.ok(content.startsWith('Observatory · optional background'));
    assert.equal(content.includes('May like clear skies'), keep !== 'mentions');
    assert.equal(content.includes('Stamps'), keep !== 'memories');
    assert.ok(content.endsWith('\n\nTrip maps?'));
  }
});

test('unified: separate bounded mention cue requires previous visible exchange for the same pair', async () => {
  for (const key of ['messages', 'input']) {
    for (const change of [null, u => u.provenance.kind = 'internal_system', u => u.__openclaw.senderId = 'guest',
      u => u.__openclaw.modelPromptProjection = {}, (_, a) => a.content[0].type = 'thinking',
      (_, a, wire) => wire[1].tool_calls = [], (_, a, wire) => wire[0].content = 'different',
      (_, a, wire) => a.content[0].text = wire[1].content = 'Observatory · background',
      (_, a, wire) => a.content[0].text = wire[1].content = 'x'.repeat(2000)]) {
      const t = turn(key);
      const user = { ...structuredClone(t.source), content: 'Ask Kit?' };
      const assistant = { role: 'assistant', content: [{ type: 'text', text: 'Or Nell?' }] };
      const wire = [{ role: 'user', content: user.content }, { role: 'assistant', content: 'Or Nell?' }];
      change?.(user, assistant, wire);
      t.event.messages.unshift({ role: 'system', content: 'Earlier' }, user, assistant);
      t.event.payload[key].unshift(...wire);
      const scenario = unified(t);
      assert.ok(await scenario.attach());
      assert.equal(scenario.reads[0].cue, 'Trip maps?');
      assert.equal(scenario.reads[0].mentionCue, change ? undefined : 'Ask Kit?\nOr Nell?', String(change));
      await scenario.end();
      assert.equal(scenario.writes[0].text, 'Trip maps?');
      assert.doesNotMatch(JSON.stringify(scenario.writes), /Kit|Nell|Earlier/);
    }
  }
});

test('unified: observation requires an explicit opt-in even with a writer; Unicode cues preserve whole characters', async () => {
  for (const capture of [undefined, false]) {
    const scenario = unified(turn(), undefined, { capture });
    assert.ok(await scenario.attach()); await scenario.end();
    assert.deepEqual(scenario.writes, []);
  }
  const t = turn();
  t.wire.content = t.source.content = '🪶' + 'x'.repeat(1999);
  const over = unified(t);
  assert.ok(await over.attach()); await over.end();
  assert.equal(over.reads[0].cue, 'x'.repeat(1999));
  assert.deepEqual(over.writes, []);
  t.wire.content = t.source.content = '🪶'.repeat(800);
  const exact = unified(t);
  assert.ok(await exact.attach()); await exact.end();
  assert.equal(exact.writes[0].text, t.source.content);
});

test('unified: WebChat replay must match both clean content and verified dispatch digest', async () => {
  for (const [body, projected, count] of [['Paper?', 'Paper?', 1], ['Other', 'Other', 0], ['Paper?', 'Other', 0]]) {
    const t = turn();
    t.source.__openclaw.transport = { clients: [{ id: 'openclaw-control-ui', mode: 'webchat' }] };
    t.source.content = t.wire.content = 'Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"reader"}}\n```\n\nPaper?';
    const testCase = unified(t);
    await testCase.attach();
    t.source.content = [{ type: 'text', text: body }];
    t.source.__openclaw.modelPromptProjection = { version: 1, text: projected };
    await testCase.end();
    assert.equal(testCase.writes.length, count);
  }
});
