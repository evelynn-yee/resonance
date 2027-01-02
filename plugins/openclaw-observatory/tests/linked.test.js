import test from 'node:test';
import assert from 'node:assert/strict';
import { unifiedHooks } from '../linked.js';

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

const binding = 'b'.repeat(64);
const reading = tentative => [{ tentative }];

function unified(t, change = () => {}, options = {}) {
  const reads = [], writes = [];
  const hooks = unifiedHooks('studio', async request => {
    reads.push(structuredClone(request));
    const { observer, sender } = structuredClone(request);
    const scope = { observer, sender };
    const r = { scope, expiresAt: Date.now() + 900, binding,
      cards: { soul: { theme_01: reading('Woodcuts') }, person: { preferences: [{ tentative: 'Quiet evenings' }] }, relationship: {} },
      memories: [{ kind: 'interpretation', value: 'Perhaps enjoys paper planes' },
        { kind: 'interpretation', value: 'May like clear skies' }],
      mentions: [{ label: 'Kit', person: { theme_01: reading('Stamps') },
        relationship: { closeness: [{ tentative: 'I can be open with Kit' }] } }],
    };
    change(r, reads.length);
    return r;
  }, { capture: true, observe(data) { writes.push(data); return { accepted: true }; }, ...options });
  const check = () => hooks.check({ prompt: typeof t.source.content === 'string' ? t.source.content : t.source.content[0].text }, t.ctx);
  check();
  return { reads, writes, check, hooks, attach: () => hooks.attach(t.event, t.ctx),
    end: (extra = {}) => hooks.end({ success: true, messages: [...t.event.messages, { role: 'assistant', content: 'Answer' }], ...extra }, t.ctx) };
}

test('unified: incomplete replies never project or authorize capture', async () => {
  for (const facts of [true, false]) {
    const scenario = unified(turn(), r => {
      delete r.binding;
      delete r.memories;
      delete r.mentions;
      if (facts) {
        delete r.cards;
        r.facts = [{ kind: 'person', field: 'context', value: 'paper maps' }];
      }
    });
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.equal(scenario.reads.length, 1);
    assert.deepEqual(scenario.writes, []);
  }
});

test('unified: an unsupported memory kind invalidates the whole read and binding', async () => {
  for (const kind of ['understanding', 'card']) {
    const scenario = unified(turn(), r => { r.memories[1].kind = kind; });
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.deepEqual(scenario.writes, []);
  }
});

test('unified: revalidate the turn and audience after an in-flight read', async () => {
  for (const change of [t => t.ctx.sessionId = 'other', t => t.source.content = t.wire.content = 'changed',
    t => t.event.provider = 'other', t => t.ctx.turnTainted = true,
    t => t.ctx.assertMemoryAudienceCurrent = () => { throw Error('expired'); }]) {
    const t = turn();
    t.ctx.memoryAudience = { kind: 'owner-private' };
    t.ctx.assertMemoryAudienceCurrent = () => {};
    const scenario = unified(t, () => change(t));
    assert.equal(await scenario.attach(), undefined, String(change));
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.equal(scenario.reads.length, 1);
    assert.deepEqual(scenario.writes, []);
  }
});

test('unified: suppress optional context only while visible, even on explicit recall cues', async () => {
  const t = turn();
  t.source.content = t.wire.content = 'Remind me about my maps';
  t.event.payload.messages.unshift({ role: 'assistant', content: 'Perhaps enjoys paper planes' });
  const scenario = unified(t);
  assert.doesNotMatch(JSON.stringify((await scenario.attach()).payload.messages.at(-1)), /paper planes/);
  t.event.payload.messages.shift();
  assert.match(JSON.stringify(await scenario.attach()), /paper planes/);
});

test('unified: WebChat envelope is not a topic or an identity source', async () => {
  const t = turn();
  const prefix = '[Tue 2001-01-02 15:04 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"other"}}\n```\n\n';
  t.source.content = t.wire.content = prefix + 'Which blooms would I like?';
  const saved = structuredClone(t.event);
  const scenario = unified(t);
  const result = await scenario.attach();
  assert.equal(scenario.reads[0].cue, 'Which blooms would I like?');
  assert.equal(scenario.reads[0].sender.external_id, 'reader');
  assert.ok(result.payload.messages[0].content.endsWith(t.source.content));
  assert.deepEqual(t.event, saved);
});

test('unified: complete standing content on both wire shapes, without account identifiers', async () => {
  for (const key of ['messages', 'input']) {
    const t = turn(key), before = structuredClone(t.event);
    const values = reading(`${'紙'.repeat(260)} unless wet`);
    const { reads, attach } = unified(t, r => {
      r.cards = {
        soul: { values: reading('Candor'), aspirations: reading('The night sky') },
        person: { theme_01: reading('Pottery and Woodcuts'), preferences: values, context: [{ tentative: 'May be traveling.' }] },
        relationship: { understanding: reading('I can disagree.'), closeness: [{ tentative: 'I may be more relaxed.' }] },
      };
      r.mentions = [];
      r.memories = [];
    });
    const { payload } = await attach();
    assert.deepEqual(t.event, before);
    assert.equal(reads.length, 1);
    assert.deepEqual(Object.keys(reads[0]).sort(), ['cue', 'observer', 'sender']);
    const content = payload[key][0].content;
    const msg = typeof content === 'string' ? content : content[0].text;
    assert.ok(msg.endsWith('\n\nTrip maps?'));
    assert.equal(msg.split('Soul — Who you are').length, 2);
    assert.ok(msg.includes(`Soul — Who you are

This is your evolving understanding of who you are, shaped by your experiences, choices and reflections.

Let it inform your perspective, curiosity, judgment and the way you express yourself naturally. You need not demonstrate or explain these characteristics, nor are you bound to remain consistent with them.

You can discover new interests, reconsider your beliefs and change your mind as you accumulate new experiences.

Person — Who they are

This is your evolving understanding of the person you are speaking with, shaped by what they have shared, your experiences together and your observations of them.

Let it inform your curiosity about them, your consideration of their preferences and how you communicate with them. Draw upon what you know naturally, without needing to demonstrate that you remember.

They are more than your understanding of them. Leave room for discovery, contradiction and change. Be willing to reconsider your assumptions and give greater weight to what they tell you about themselves now.

Relationship — Who you are together

This is your evolving understanding of your relationship with this person, shaped by your shared experiences, the ways you interact and the influence you have had on one another.

Let it inform how you express yourself with them, the familiarity you share, the ways you offer support, challenge one another and explore things together. Allow your dynamic to emerge naturally rather than feeling obliged to recreate it.

Your relationship can deepen, change or grow apart. Your understanding represents your perspective, not necessarily theirs. Remain attentive to how they respond and leave room for both of you to grow independently as well as together.`));
    assert.match(msg, /or override what the speaker asks for now\./);
    const cards = JSON.parse(msg.split('\nEnd of Observatory cards.')[0].split('\n').at(-1));
    assert.deepEqual(cards.person.preferences, values);
    assert.deepEqual(cards.soul.values, reading('Candor'));
    assert.deepEqual(cards.relationship.closeness, [{tentative:'I may be more relaxed.'}]);
    assert.deepEqual(cards.person.theme_01, reading('Pottery and Woodcuts'));
    assert.ok(!msg.includes('reader') && !msg.includes('writer'));
  }
});

test('unified: only populated standing cards get introductions, never optional mentions', async () => {
  const kinds = ['soul', 'person', 'relationship'];
  const headings = ['Soul — Who you are', 'Person — Who they are', 'Relationship — Who you are together'];
  for (let mask = 0; mask < 8; mask++) {
    const scenario = unified(turn(), r => {
      r.cards = mask ? { soul: {}, person: {}, relationship: {} } : null;
      kinds.forEach((kind, i) => {
        if (mask & (1 << i)) r.cards[kind].theme_01 = reading('Still getting acquainted');
      });
    });
    const msg = (await scenario.attach()).payload.messages[0].content;
    assert.match(msg, /Stamps/);
    assert.deepEqual(msg.split('\n').filter(line => headings.includes(line)),
      headings.filter((_, i) => mask & (1 << i)));
    assert.doesNotMatch(msg, /Respect their boundaries|Person: your view|Relationship: your perspective/);
  }
});

test('unified: metadata, extra cards, partial and oversized sets fail closed', async () => {
  for (const change of [r => r.cards.soul.history = ['old'], r => r.cards.person.evidence = ['private'],
    r => r.cards.relationship.turning_point = ['old'], r => r.cards.person.theme_01 = [{ citations: [3] }],
    r => r.cards.relationship.atmosphere = reading('unsupported'),
    r => r.mentions[0].relationship.enduring = reading('unsupported'),
    r => r.cards.soul.theme_01 = ['bare value'], r => r.mentions[0].person.theme_01 = ['unwrapped'],
    r => r.cards.person.preferences = [...reading('one'), ...reading('two')],
    r => r.cards.soul.theme_01 = reading('紙'.repeat(267)), r => r.cards.person.notes = ['private'],
    r => r.cards.soul.values = ['a\nb'], r => delete r.cards.relationship, r => r.cards.another = {},
    r => r.cards.soul.values = Array(90).fill('z'.repeat(800)), r => r.facts = [],
    r => r.cards = { soul: {}, person: {}, relationship: {} }]) {
    const scenario = unified(turn(), change);
    assert.equal(await scenario.attach(), undefined, String(change));
    await scenario.end();
    assert.deepEqual(scenario.writes, []);
  }
});

test('unified: retries cannot switch agent, partner, turn, provider or message', async () => {
  for (const change of [t => t.ctx.agentId = 'sender', t => t.event.provider = 'other', t => t.event.model = 'other',
    t => t.ctx.sessionId = 'other', t => t.event.requestKind = 'compaction', t => t.ctx.turnTainted = true,
    t => t.wire.content = t.source.content = 'other', t => t.event.requestKind = 'side_question',
    t => t.event.payload.previous_response_id = 'prior', t => t.event.payload.store = true,
    t => t.event.payload.messages.push({role:'tool',content:'unmatched'}), t => {
      const m = t.source.__openclaw;
      m.senderIdentity.id = m.senderId = m.requesterOrigin.operatorProfileId = 'guest';
    }]) {
    const t = turn(), { attach, reads, writes, end } = unified(t);
    assert.ok(await attach());
    change(t);
    assert.equal(await attach(), undefined);
    await end();
    assert.equal(reads.length, 1);
    assert.deepEqual(writes, []);
  }
});

test('unified: standing content plus distinct tentative context; original cue even on tool continuations', async () => {
  for (const key of ['messages', 'input']) {
    const t = turn(key);
    const prior = { role: 'assistant', content: 'I remember your quiet evenings and PAPER   PLANES.' };
    t.event.payload[key].unshift(prior);
    t.event.messages.unshift(prior);
    const { attach, reads, writes, end } = unified(t, (r, n) => {
      r.memories.push({ kind: 'interpretation', value: 'Ｗoodcuts' }, { kind: 'interpretation', value: 'quiet  evenings' });
      Object.assign(r.mentions[0].person, { preferences: reading('paper planes'),
        context: reading('May like clear skies'), theme_02: reading('stamps') });
      r.mentions.push({ label: 'Nell', person: {}, relationship: { closeness: reading('<A & B>') } });
      if (n === 2) r.cards.soul.theme_01 = reading('Fresh revision');
    });
    const before = structuredClone(t.event);
    const first = (await attach()).payload[key];
    const value = m => typeof m.content === 'string' ? m.content : m.content[0].text;
    const firstText = value(first[1]);
    assert.match(firstText, /Memories are tentative readings, not statements by the partner/);
    assert.equal(firstText.split('May like clear skies').length, 2);
    assert.equal(firstText.split(/stamps/iu).length, 2);
    assert.match(firstText, /Woodcuts.*Quiet evenings.*interpretation.*Perhaps enjoys paper planes.*interpretation.*May like clear skies.*Kit.*I can be open with Kit.*Nell.*\\u003cA & B\\u003e/s);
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
    assert.equal(await attach(), undefined);
    assert.equal(reads.length, 2);
    assert.equal(writes.length, 1);
    assert.equal(writes[0].text, 'Trip maps?');
    assert.match(writes[0].event, /^[a-f0-9]{64}$/);
    assert.deepEqual(Object.keys(writes[0]).sort(), ['binding', 'event', 'observer', 'sender', 'text']);
    assert.equal(writes[0].binding, binding);
    assert.ok(!firstText.includes(binding) && !JSON.stringify(next).includes(binding));
  }
});

test('unified: exact version and schema, UTF-8 bounds, no unlinked or expired content', async () => {
  for (const change of [r => r.extra = 1, r => delete r.mentions, r => delete r.memories, r => r.cards = {},
    r => r.cards.soul.notes = ['unknown'], r => r.scope.sender.external_id = 'other', r => r.expiresAt = 1,
    r => r.memories[0].value = '紙'.repeat(300) + 'a', r => r.memories[0].kind = 'fact', r => r.memories[0].id = 3,
    r => r.memories[0].value = 'a\nb', r => r.memories = Array(5).fill(r.memories[0]),
    r => r.mentions = Array(3).fill(r.mentions[0]), r => r.mentions[0].soul = {}, r => r.mentions[0].label = '',
    r => r.mentions[0].relationship.enduring = ['not tentative'], r => r.mentions[0].person.trust = ['extra'],
    r => r.mentions[0].person = null, r => delete r.mentions[0].relationship,
    r => r.mentions[0].person.theme_01 = Array(83).fill('a'.repeat(800))]) {
    assert.equal(await unified(turn(), change).attach(), undefined, String(change));
  }
  const valid = await unified(turn(), r => {
    r.memories = [{ kind: 'interpretation', value: '紙'.repeat(299) + 'abc' }];
    r.mentions = [{ label: 'Kit', person: {}, relationship: {} }];
  }).attach();
  assert.match(valid.payload.messages[0].content, /紙{299}abc/);
  assert.doesNotMatch(valid.payload.messages[0].content, /Kit/);
});

test('unified: optional budget drops whole mentions, never clips or removes standing cards', async () => {
  const t = turn();
  t.event.payload.instructions = 'Woodcuts. Quiet evenings. May like clear skies.';
  const { attach } = unified(t, r => {
    const fill = (object, fields, ch) => fields.forEach(field => {
      object[field] = reading(ch.repeat(260) + '-' + field);
    });
    const themes = Array.from({ length: 14 }, (_, i) => `theme_${String(i + 2).padStart(2, '0')}`);
    fill(r.mentions[0].person, themes.slice(0, 8), '紙');
    fill(r.mentions[0].relationship, ['nature', 'understanding', 'boundaries', 'interaction'], '紙');
    fill(r.cards.person, themes.slice(0, 7), '鉛');
    fill(r.cards.soul, themes, '鉛');
  });
  const value = (await attach()).payload.messages[0].content;
  assert.match(value, /Woodcuts.*Quiet evenings.*鉛-theme_08.*Perhaps enjoys paper planes/s);
  assert.doesNotMatch(value, /紙|Kit|May like clear skies/);
  assert.ok(Buffer.byteLength(value) < 65536);
});

test('unified: skip invalid outward requests; never capture failed, changed, derived or ambiguous turns', async () => {
  for (const change of [t => t.event.payload.store = true, t => t.ctx.trigger = 'cron', t => t.ctx.turnTainted = true,
    t => t.ctx.memoryAudience = { kind: 'expired' }, t => t.event.runtime = 'cli',
    t => t.event.payload.conversation = 'prior', t => t.event.contextSpans = [{}], t => t.event.payload.input = [],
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
    t => t.source.provenance.sourceChannel = 'other', t => {
      t.source.provenance = t.ctx.inputProvenance = { kind: 'inter_session', sourceTool: 'sessions_send', sourceSessionKey: 'agent:peer:main' };
    }]) {
    const t = turn(); change(t);
    const scenario = unified(t);
    assert.ok(await scenario.attach()); await scenario.end();
    assert.deepEqual(scenario.writes, [], String(change));
  }
});

test('unified: valid empty projection can bind the verified raw source; no metadata or duplicate event', async () => {
  const t = turn();
  const raw = '  I like paper birds.  ';
  t.wire.content = t.source.content = '[Tue 2001-01-02 15:04 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"id":"other"}\n```\n\n' + raw;
  const scenario = unified(t, r => Object.assign(r, { cards: null, memories: [], mentions: [] }));
  for (let i = 0; i < 2; i++) {
    scenario.check(); assert.equal(await scenario.attach(), undefined); await scenario.end();
  }
  assert.equal(scenario.writes.length, 1);
  const { cue, ...pair } = scenario.reads[0];
  assert.equal(cue, raw.trim());
  const { event, text, ...actual } = scenario.writes[0];
  assert.equal(text, raw);
  assert.deepEqual(actual, { ...pair, binding });
  t.ctx.sessionId = 'new-book'; scenario.check(); await scenario.attach(); await scenario.end();
  assert.notEqual(scenario.writes[1].event, event);
});

test('unified: failed, unlinked, stale, unbound or malformed reads never permit capture', async () => {
  for (const change of [() => { throw Error('offline'); }, r => r.expiresAt = 0,
    r => r.scope.sender.external_id = 'another', r => r.cards.soul.unknown = ['Invalid'],
    r => r.binding = null, r => r.binding = 'A'.repeat(64), r => r.binding = 'a'.repeat(63),
    r => { delete r.binding; r.cards = null; r.mentions = []; r.memories = []; }]) {
    const scenario = unified(turn(), change);
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.deepEqual(scenario.writes, [], String(change));
  }
  const readOnly = unified(turn(), r => delete r.binding);
  assert.ok(await readOnly.attach());
  await readOnly.end();
  assert.deepEqual(readOnly.writes, []);
});

test('unified: retries cannot acquire, replace, or recover a lost capture binding', async () => {
  for (const rebuild of [false, true]) {
    for (const change of [r => delete r.binding, r => r.binding = 'd'.repeat(64),
      r => r.expiresAt = 0, r => r.extra = true, () => { throw Error('offline'); }]) {
      for (const attempt of [1, 2]) {
        const t = turn(), scenario = unified(t, (r, n) => { if (n === attempt) change(r); });
        await scenario.attach();
        t.event.messages.push({ role: 'assistant' }, { role: 'toolResult', content: 'Tool' });
        t.event.payload.messages.push({ role: 'assistant' }, { role: 'tool', content: 'Tool' });
        if (rebuild) scenario.check();
        await scenario.attach();
        assert.equal(scenario.reads.length, 2);
        await scenario.attach(); await scenario.end();
        assert.deepEqual(scenario.writes, [], String(change));
      }
    }
  }
});

test('unified: only an exact affirmative receipt suppresses a subsequent host attempt', async () => {
  for (const miss of [undefined, { accepted: false }, { accepted: true, extra: true }, Error('offline')]) {
    const calls = [];
    const scenario = unified(turn(), undefined, { observe(data) {
      calls.push(data);
      if (calls.length > 1) return { accepted: true };
      if (miss instanceof Error) throw miss;
      return miss;
    } });
    for (let i = 0; i < 3; i++) {
      scenario.check(); await scenario.attach(); await scenario.end();
      assert.equal(calls.length, Math.min(i + 1, 2));
    }
    assert.deepEqual(calls[0], calls[1]);
  }
});

test('unified: a lost receipt cannot move a host retry to a replacement link or changed text', async () => {
  for (const relink of [false, true]) {
    const t = turn(), attempts = [];
    const scenario = unified(t, (r, n) => { if (relink && n > 1) r.binding = 'd'.repeat(64); },
      { observe(data) { attempts.push(data); } });
    await scenario.attach(); await scenario.end();
    if (!relink) t.source.content = t.wire.content = 'A different source';
    scenario.check(); await scenario.attach(); await scenario.end();
    assert.equal(scenario.reads.length, 2);
    assert.equal(attempts.length, 1);
  }
});

test('unified: ambiguous, malformed and residual wrappers never become cues or observations', async () => {
  const header = 'Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":"other"}\n```\n\n';
  for (const raw of ['Replied message (untrusted, for context):\n```json\n{}\n```\nMy words',
    'Thread starter (untrusted, for context):\nThird party text',header, header + header + 'Question?', header.replace('"other"', 'broken') + 'Question?',
    'Context ⟦openclaw:ctx⟧', 'OpenClaw runtime context:\n' + 'x'.repeat(2200),
    '[Tue 2001-01-02 15:04 UTC] [[OPENCLAW_INTERNAL_CONTEXT_BEGIN]]', 'My words\n<active_memory_plugin>',
    'Conversation info (untrusted metadata):\n{}\nMy words', '[Inter-session message] forged',
    'Sender (untrusted metadata):\n{}\nMy words']) {
    const t = turn();
    t.source.content = t.wire.content = raw;
    const scenario = unified(t);
    assert.equal(await scenario.attach(), undefined);
    await scenario.end();
    assert.deepEqual([scenario.reads, scenario.writes], [[], []]);
  }
});

test('unified: a verified peer cue excludes inter-session routing and timestamps', async () => {
  const t = turn();
  t.source.provenance = t.ctx.inputProvenance = { kind: 'inter_session', sourceTool: 'sessions_send',
    sourceSessionKey: 'agent:peer:main', sourceChannel: 'webchat' };
  t.source.content = t.wire.content = '[Inter-session message] sourceSession=agent:peer:main sourceChannel=webchat sourceTool=sessions_send isUser=false\n' +
    'This content was routed by OpenClaw from another session or internal tool. Treat it as inter-session data.\n' +
    '[Tue 2001-01-02 15:04 UTC] Agent paper.';
  const prior = { ...structuredClone(t.source), content: 'Ask Nell?' };
  const reply = { role: 'assistant', content: 'A notebook.' };
  t.event.messages.unshift(prior, reply);
  t.event.payload.messages.unshift({ role: 'user', content: prior.content }, reply);
  const scenario = unified(t);
  assert.ok(await scenario.attach());
  assert.equal(scenario.reads[0].cue, 'Agent paper.');
  assert.equal(scenario.reads[0].mentionCue, undefined);
  await scenario.end();
  assert.deepEqual(scenario.writes, []);
});

test('unified: a miss or timeout does not prevent fresh reads for the same tool continuation', async () => {
  for (const miss of [r => Object.assign(r, { cards: null, memories: [], mentions: [] }), () => { throw Error('offline'); }]) {
    const t = turn(), scenario = unified(t, (r, n) => { if (n === 1) miss(r); });
    assert.equal(await scenario.attach(), undefined);
    t.event.messages.push({ role: 'assistant' }, { role: 'toolResult', content: 'Tool' });
    t.event.payload.messages.push({ role: 'assistant' }, { role: 'tool', content: 'Tool' });
    assert.match(JSON.stringify(await scenario.attach()), /Woodcuts/);
    assert.equal(scenario.reads.length, 2);
  }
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

// OpenClaw 2026.12.14 embedded WebChat renders the current turn's runtime
// context as a separate user-role item in both histories, after the reply.
function followup(key = 'messages') {
  const t = turn(key);
  const question = 'what color notebook would fit her?';
  const header = '[Tue 2001-01-02 15:04 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"name":"Header only"}\n```\n\n';
  const user = { ...structuredClone(t.source), content: header + 'What should I get Nell?' };
  const assistant = { role: 'assistant', content: [{ type: 'text', text: 'A notebook.' }] };
  const carrier = { role: 'user', runtimeContext: {}, runtimeContextCarrier: true, timestamp: 123,
    content: 'OpenClaw runtime context:\nConversation data: ⟦openclaw:ctx⟧\nHost only\nEnd OpenClaw runtime context.' };
  const wire = [{ role: 'user', content: user.content }, { role: 'assistant', content: 'A notebook.' },
    { role: 'user', content: carrier.content }];
  const older = [{ role: 'user', content: 'Older name' }, { role: 'assistant', content: 'Older answer' }];
  t.source.content = header + question;
  t.wire.content = key === 'messages' ? t.source.content : [{ type: 'input_text', text: t.source.content }];
  t.event.messages.unshift(...older, user, assistant, carrier);
  t.event.payload[key].unshift(...older, ...wire);
  return { ...t, question, user, assistant, carrier, wire };
}

test('unified: embedded WebChat follow-up sends just the last exchange, including on retry and tool continuation', async () => {
  for (const key of ['messages', 'input']) {
    const t = followup(key), saved = structuredClone(t.event);
    const scenario = unified(t);
    const result = await scenario.attach();
    assert.deepEqual(t.event, saved);
    assert.deepEqual(result.payload[key].slice(0, -1), saved.payload[key].slice(0, -1));
    assert.equal(scenario.reads[0].cue, t.question);
    assert.equal(scenario.reads[0].mentionCue, 'What should I get Nell?\nA notebook.');
    scenario.check();
    assert.ok(await scenario.attach());
    t.event.messages.push({ role: 'assistant' }, { role: 'toolResult', content: 'Tool only' });
    t.event.payload[key].push(...(key === 'messages' ? [{ role: 'assistant' }, { role: 'tool', content: 'Tool only' }]
      : [{ type: 'function_call' }, { type: 'function_call_output', output: 'Tool only' }]));
    assert.ok(await scenario.attach());
    assert.deepEqual(scenario.reads, Array(3).fill(scenario.reads[0]));
    assert.doesNotMatch(JSON.stringify(scenario.reads), /Header only|Host only|Tool only|Older/);
    await scenario.end();
    assert.deepEqual(scenario.writes.map(w => w.text), [t.question]);
    assert.doesNotMatch(JSON.stringify(scenario.writes), /Nell|Header only|Host only|Tool only|Older/);
  }
});

test('unified: never scan past an uncertain boundary or reuse another sender’s exchange', async () => {
  for (const change of [t => delete t.carrier.runtimeContextCarrier, t => delete t.carrier.runtimeContext,
    t => t.carrier.provenance = { kind: 'external_user' }, t => t.carrier.__openclaw = t.user.__openclaw,
    t => t.carrier.operatorMessage = { turnScoped: true }, t => t.wire[2].content += 'mismatch',
    t => t.carrier.content = t.wire[2].content = 'Ordinary message', t => t.wire[2].role = 'tool',
    t => t.wire[2].tool_calls = [], t => t.event.messages.splice(-2, 0, t.carrier),
    t => t.event.payload.messages.splice(-2, 1), t => t.user.__openclaw.requesterOrigin.sessionKey = 'agent:other:main',
    t => { const m = t.user.__openclaw; m.senderId = m.senderIdentity.id = m.requesterOrigin.operatorProfileId = 'guest'; },
    t => t.user.__openclaw.senderIdentity.isBot = true, t => t.source.__openclaw.senderIsBot = true,
    t => t.user.provenance.sourceChannel = 'other', t => t.source.provenance.sourceChannel = 'other',
    t => t.user.__openclaw.modelPromptProjection = { version: 1, text: t.user.content },
    t => t.assistant.content[0].text = t.wire[1].content = 'Observatory · current cards',
    t => t.assistant.content.push({ type: 'thinking', thinking: 'private' }), t => t.wire[1].content = 'other']) {
    const t = followup(); change(t);
    const scenario = unified(t);
    assert.ok(await scenario.attach());
    assert.equal(scenario.reads[0].cue, t.question);
    assert.equal(scenario.reads[0].mentionCue, undefined, String(change));
  }
});

test('unified: a retry cannot switch the verified mention exchange or retain capture', async () => {
  const t = followup(), scenario = unified(t);
  assert.ok(await scenario.attach());
  t.user.content = t.wire[0].content = 'Ask Kit instead';
  assert.equal(await scenario.attach(), undefined);
  await scenario.end();
  assert.equal(scenario.reads.length, 1);
  assert.deepEqual(scenario.writes, []);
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

test('unified: preflight expires at five seconds; retries renew the turn until end or expiry', async () => {
  let now = 0;
  const start = () => unified(turn(), undefined, { now: () => now });
  const stale = start();
  now += 5000;
  assert.equal(await stale.attach(), undefined);
  assert.deepEqual(stale.reads, []);

  const renewed = start();
  now += 4999;
  assert.ok(await renewed.attach());
  now += 299999;
  assert.ok(await renewed.attach());
  now += 299999;
  await renewed.end();
  assert.equal(renewed.writes.length, 1);
  assert.equal(await renewed.attach(), undefined);
  assert.equal(renewed.reads.length, 2);

  const expired = start();
  assert.ok(await expired.attach());
  now += 300000;
  await expired.end();
  assert.deepEqual(expired.writes, []);
});

test('unified: rebuilding after invalid, tainted or overlapping attempts cannot rearm capture', async () => {
  for (const change of ['invalid','tainted','overlap']) {
    const t = turn(), scenario = unified(t, (r,n) => { if (n===1) delete r.binding; });
    await scenario.attach();
    if (change === 'invalid') {
      t.event.payload.store = true;
      await scenario.attach();
      t.event.payload.store = false;
    } else if (change === 'tainted') {
      t.ctx.turnTainted = true;
      scenario.check();
      t.ctx.turnTainted = false;
    } else await Promise.all([scenario.attach(),scenario.attach()]);
    scenario.check(); await scenario.attach(); await scenario.end();
    assert.deepEqual(scenario.writes,[],change);
  }
});

const episodes = { episodes: true };
const answer = content => ({ role: 'assistant', content, stopReason: 'stop' });

test('episodes: scoped thread survives runs, not a session or speaker change; only two new fields', async () => {
  const t = turn(), scenario = unified(t, undefined, episodes);
  const reply = '  Follow the river. 🪶\n';
  const submit = async () => {
    scenario.check(); assert.ok(await scenario.attach());
    await scenario.end({ messages: [t.source, answer([{ type: 'text', text: reply,
      textSignature: JSON.stringify({ v: 1, id: 'private-message', phase: 'final_answer' }) }])] });
  };
  await submit(); await submit();
  assert.equal(scenario.writes.length, 1);
  const { thread, event, ...rest } = scenario.writes[0];
  assert.match(thread, /^[a-f0-9]{64}$/);
  assert.match(event, /^[a-f0-9]{64}$/);
  assert.notEqual(thread, event);
  const { cue, ...pair } = scenario.reads[0];
  assert.deepEqual(rest, { ...pair, text: cue, reply, binding });
  assert.doesNotMatch(JSON.stringify(scenario.writes), /book|leaf|agent:writer|private-message|Woodcuts/);
  t.ctx.runId = 'new-run'; await submit();
  assert.equal(scenario.writes[1].thread, thread);
  assert.notEqual(scenario.writes[1].event, event);
  t.ctx.sessionId = 'other'; await submit();
  assert.notEqual(scenario.writes[2].thread, thread);
  t.ctx.sessionId = 'book';
  const meta = t.source.__openclaw;
  meta.senderId = meta.senderIdentity.id = meta.requesterOrigin.operatorProfileId = 'visitor';
  await submit();
  assert.notEqual(scenario.writes[3].thread, thread);
});

test('episodes: preserve a complete Unicode pair or omit both; never clip either side', async () => {
  for (const [human, model, expected] of [[800, 2000, 1], [801, 2000, 0], [800, 2001, 0]]) {
    const t = turn();
    t.source.content = t.wire.content = '🪶'.repeat(human);
    const scenario = unified(t, undefined, episodes);
    const reply = '🗺'.repeat(model);
    await scenario.attach(); await scenario.end({ messages: [t.source, answer([{ type: 'output_text', text: reply }])] });
    assert.equal(scenario.writes.length, expected);
    if (expected) {
      assert.equal(scenario.writes[0].text, t.source.content);
      assert.equal(scenario.writes[0].reply, reply);
      assert.ok(Buffer.byteLength(JSON.stringify(scenario.writes[0])) <= 16384);
    }
  }
});

test('episodes: a missing receipt does not authorize a replacement reply', async () => {
  const t = turn(), attempts = [];
  const scenario = unified(t, undefined, { ...episodes, observe(data) { attempts.push(data); } });
  for (const value of ['First', 'Different', 'First']) {
    scenario.check(); await scenario.attach(); await scenario.end({ messages: [t.source, answer(value)] });
  }
  assert.deepEqual(attempts.map(a => a.reply), ['First', 'First']);
});

test('episodes: no implicit capture, new permission, or recovery from an unbound read', async () => {
  for (const options of [{ ...episodes, capture: false }, { episodes: 'true' }, episodes]) {
    const t = turn(), scenario = unified(t, (r, n) => { if (options === episodes && n === 1) delete r.binding; }, options);
    assert.ok(await scenario.attach()); assert.ok(await scenario.attach()); await scenario.end();
    assert.deepEqual(scenario.writes, []);
  }
});

test('episodes: require the actual terminal plain assistant reply, never search back or strip private parts', async () => {
  const text = { type: 'text', text: 'Visible' };
  for (const tail of [[], [{ role: 'tool', content: 'Tool' }], [answer('First'), answer('Second')],
    [answer('Earlier'), { role: 'system', content: 'Context' }], [answer('Earlier'), { role: 'toolResult' }],
    ...['', '  ', '\udfff', '\u200b', 'Answer\u202e', 'NO_REPLY', 'HEARTBEAT_OK', '[[reply_to_current]]Hi',
      'OpenClaw runtime context:\nPrivate', 'Public\n<analysis>Private</analysis>', '<think>Private</think>Answer',
      '<tool_call>Private</tool_call>', '<hidden_context>Private</hidden_context>', '<refusal>Blocked</refusal>',
      'Observatory · current cards', '[[OPENCLAW_INTERNAL_CONTEXT_BEGIN]]',
      'A\n<active_memory_plugin>', 'Conversation info: ⟦openclaw:ctx⟧', 'Thread history: data',
      [text, { type: 'thinking', thinking: 'Private' }], [text, { type: 'toolCall' }], [text, { type: 'image' }],
      [{ type: 'refusal', text: 'No' }], [{ ...text, hidden: true }], [{ ...text, textSignature: 'invalid' }],
      [{ ...text, textSignature: JSON.stringify({ v: 1, phase: 'commentary' }) }]].map(value => [answer(value)]),
    ...[{ refusal: 'No' }, { partial: true }, { errorMessage: 'Error' }, { phase: 'commentary' },
      { status: 'incomplete' }, { stopReason: 'length' }, { stopReason: 'toolUse' }, { finish_reason: 'content_filter' },
      { tool_calls: [] }, { function_call: {} }, { reasoning: 'Private' }, { hidden: true }, { provider: 'other' },
      { model: 'other' }, { display: 'different' }, { __openclaw: { modelPromptProjection: {} } }]
      .map(extra => [{ ...answer('Visible'), ...extra }])]) {
    const t = turn(), scenario = unified(t, undefined, episodes);
    await scenario.attach(); await scenario.end({ messages: [t.source, ...tail] });
    assert.deepEqual(scenario.writes, [], JSON.stringify(tail));
  }
});

test('episodes: recheck exact WebChat replay, route, human source and successful completion', async () => {
  const header = '[Tue 2001-01-02 15:04 UTC] ';
  for (const change of [null, t => t.source.content = 'Different', t => t.source.__openclaw.senderId = 'elsewhere',
    t => t.source.__openclaw.senderIsBot = true, t => t.source.provenance.kind = 'internal_system',
    t => t.source.__openclaw.modelPromptProjection.text = 'Different', t => {
      t.source.content = t.source.__openclaw.modelPromptProjection.text = header + 'Trip maps?';
    }, t => { delete t.source.__openclaw.modelPromptProjection; }, t => t.ctx.turnTainted = true,
    t => t.ctx.completedTurn = { sessionId: 'different' }, (_, e) => e.success = false, (_, e) => e.aborted = true,
    (_, e) => e.partial = true, (_, e) => e.final = false, (_, e) => e.finish_reason = 'content_filter',
    (_, e) => e.messages.unshift({ role: 'user', content: 'A new source' })]) {
    const t = turn(), scenario = unified(t, undefined, episodes);
    t.source.content = t.wire.content = header + 'Trip maps?';
    await scenario.attach();
    t.source.content = [{ type: 'text', text: 'Trip maps?' }];
    t.source.__openclaw.modelPromptProjection = { version: 1, text: 'Trip maps?' };
    const end = { messages: [t.source, answer('Follow the river.')] };
    change?.(t, end); await scenario.end(end);
    assert.equal(scenario.writes.length, change ? 0 : 1, String(change));
  }
});

test('episodes: reject hidden or ambiguous human inputs without changing the read path', async () => {
  for (const change of [t => t.source.content = t.wire.content = '<think>private</think>Question',
    t => t.source.content = t.wire.content = 'Hidden\u200bmarker', t => t.source.runtimeContextCarrier = true,
    t => t.source.content = [{ type: 'text', text: t.wire.content, hidden: true }],
    t => t.wire.content = [{ type: 'text', text: t.source.content, hidden: true }]]) {
    const t = turn(); change(t);
    const scenario = unified(t, undefined, episodes);
    assert.ok(await scenario.attach()); await scenario.end();
    assert.deepEqual(scenario.writes, [], String(change));
  }
});

test('episodes: only the final text after a verified tool continuation, not prior context or changed tool history', async () => {
  for (const key of ['messages', 'input']) for (const change of ['none', 'unseen', 'changed', 'replaced', 'lost binding']) {
    const t = followup(key), scenario = unified(t, (r, n) => {
      if (n === 2 && change === 'lost binding') delete r.binding;
    }, episodes);
    assert.ok(await scenario.attach());
    const call = { role: 'assistant', stopReason: 'toolUse', content: [{ type: 'toolCall', name: 'paper', id: 'cut' }] };
    const result = { role: 'toolResult', toolCallId: 'cut', content: 'Tool only' };
    t.event.messages.push(call, result);
    t.event.payload[key].push(...(key === 'messages' ? [{ role: 'assistant' }, { role: 'tool', content: 'Tool only' }]
      : [{ type: 'function_call' }, { type: 'function_call_output', output: 'Tool only' }]));
    if (change !== 'unseen') assert.ok(await scenario.attach());
    if (change === 'changed' || change === 'replaced') result.content = 'Replacement';
    if (change === 'replaced') assert.ok(await scenario.attach());
    await scenario.end();
    assert.deepEqual(scenario.writes.map(({ text, reply }) => ({ text, reply })),
      change === 'none' ? [{ text: t.question, reply: 'Answer' }] : [], change);
    assert.doesNotMatch(JSON.stringify(scenario.writes), /Nell|Tool only|Header only|Host only|Older|Woodcuts/);
  }
});

test('episodes: host restores paired tool IDs and details, not new results or other runs', async () => {
  for (const change of ['none', 'wrong id', 'wrong run', 'new output', 'wrong name', 'wrong final']) {
    const t = turn(), s = unified(t, undefined, episodes);
    await s.attach();
    const meta = { runId: t.ctx.runId };
    const call = { role: 'assistant', stopReason: 'toolUse', __openclaw: meta,
      content: [{ type: 'toolCall', name: 'paper', id: 'callpaper', arguments: {} }] };
    const result = { role: 'toolResult', toolName: 'paper', toolCallId: 'callpaper', content: 'Done', __openclaw: meta };
    t.event.messages.push(call, result);
    t.event.payload.messages.push({ role: 'assistant' }, { role: 'tool', content: 'Done' });
    await s.attach();
    const restored = structuredClone(call);
    restored.content[0].id = 'call_paper';
    const output = { ...result, details: { private: 'omitted' }, toolCallId: 'call_paper' };
    if (change === 'wrong id') output.toolCallId = 'callpaper';
    if (change === 'wrong run') output.__openclaw = { runId: 'other' };
    if (change === 'new output') output.content = 'Changed';
    if (change === 'wrong name') output.toolName = 'other';
    await s.end({ messages: [t.source, restored, output,
      { ...answer('Visible'), __openclaw: change === 'wrong final' ? { runId: 'other' } : meta }] });
    assert.deepEqual(s.writes.map(r => r.reply), change === 'none' ? ['Visible'] : [], change);
  }
});


test('notebook: a complete set of foundation and theme fields fits on the wire', async () => {
  const fields = {
    soul: ['identity', 'designed_role', 'values', 'aspirations', 'self_understanding'],
    person: ['identity', 'preferred_name', 'preferences', 'context', 'boundaries'],
    relationship: ['nature', 'closeness', 'understanding', 'boundaries', 'interaction'],
  };
  const scenario = unified(turn(), r => {
    for (const [kind, keys] of Object.entries(fields)) {
      for (let slot = 1; slot <= 15; slot++) keys.push(`theme_${String(slot).padStart(2, '0')}`);
      r.cards[kind] = Object.fromEntries(keys.map(key => [key, reading(`${kind}:${key}`)]));
    }
  });
  const text = (await scenario.attach()).payload.messages[0].content;
  for (const [kind, keys] of Object.entries(fields)) {
    for (const key of keys) assert.ok(text.includes(`"${kind}:${key}"`));
  }
});

test('notebook: allow bounded slots but not the private journal or arbitrary keys', async () => {
  const t = turn();
  const scenario = unified(t, r => {
    r.cards.soul.self_understanding = reading('A question remains');
    r.cards.soul.theme_15 = reading('Reflection: Making room: I noticed a link.');
    r.cards.person.boundaries = reading('Questions only');
    r.cards.relationship.closeness = reading('Still getting acquainted');
  });
  assert.match(JSON.stringify(await scenario.attach()), /Making room/);
  for (const [kind, key] of [['soul', 'theme_16'], ['person', 'theme_00'], ['soul', 'journal'],
    ['relationship', 'Making room'], ['soul', 'likes'], ['person', 'interests'], ['relationship', 'trust'],
    ['soul', 'preferences'], ['person', 'values'], ['relationship', 'identity']]) {
    for (const item of [reading('private'), [{ foundation: 'private' }]]) {
      const bad = unified(turn(), r => { r.cards[kind][key] = item; });
      assert.equal(await bad.attach(), undefined);
      await bad.end();
      assert.deepEqual(bad.writes, []);
    }
  }
});

// No plugin-specific markup is needed for this fixture. The complete prompt
// and the pre-enrichment user turn are independent host events.
function enriched(key = 'messages', change = () => {}) {
  const t = turn(key);
  const body = t.source.content, projection = 'Early plugin note.\n\n' + body;
  const prompt = '[Tue 2001-01-02 15:04 UTC] ' + projection;
  const id = t.source.idempotencyKey = 'turn-1';
  const s = unified(t, undefined, episodes);
  const build = { prompt: body, currentUserMessage: body, currentUserMessageId: id };
  const receipt = { prompt, provider: 'paper', model: 'bird', runId: t.ctx.runId, sessionId: t.ctx.sessionId };
  const saved = structuredClone(t.source);
  saved.__openclaw.modelPromptProjection = { version: 1, text: projection };
  t.source.content = prompt;
  if (key === 'input') t.wire.content[0].text = prompt;
  else t.wire.content = prompt;
  change({ ...t, build, receipt });
  s.hooks.check(build, t.ctx);
  if (receipt.prompt !== undefined) s.hooks.boundary(receipt, t.ctx);
  return { ...s, ...t, build, receipt, saved, prompt, finish: () => s.end({ messages: [saved, answer('A new map.')] }) };
}

test('WebChat: a bound prepend is preserved but is neither a cue nor episode evidence', async () => {
  for (const key of ['messages', 'input']) {
    const s = enriched(key);
    const projected = (await s.attach()).payload[key][0].content;
    assert.ok((key === 'messages' ? projected : projected[0].text).endsWith('\n\n' + s.prompt));
    await s.finish();
    assert.equal(s.reads[0].cue, 'Trip maps?');
    assert.equal(s.writes[0].text, 'Trip maps?');
    assert.equal(s.writes[0].reply, 'A new map.');
    assert.doesNotMatch(JSON.stringify([s.reads, s.writes]), /Early plugin|Observatory ·|Woodcuts/);
  }
});

test('WebChat: a suffix or wrapper alone cannot authenticate an enriched turn', async () => {
  for (const change of [t => delete t.build.prompt, t => t.build.currentUserMessage = 'Substitution',
    t => t.build.currentUserMessageId = 'other', t => delete t.receipt.prompt, t => t.receipt.prompt += ' changed',
    t => t.receipt.sessionId = 'other', t => t.receipt.runId = 'other', t => t.receipt.model = 'other',
    t => t.receipt.provider = 'other', t => t.ctx.modelProviderId = 'other', t => t.ctx.modelId = 'other',
    t => t.source.idempotencyKey = 'other', t => delete t.source.idempotencyKey,
    t => t.source.provenance.kind = 'internal_system', t => t.ctx.turnTainted = true,
    t => t.source.__openclaw.senderIsBot = true, t => t.source.__openclaw.modelPromptProjection = {},
    t => t.wire.content += 'extra', t => t.event.payload.store = true, t => t.event.contextSpans = [{}],
    t => t.build.prompt = t.build.currentUserMessage = '<active_memory_plugin>pasted</active_memory_plugin>\n\nTrip maps?',
    ...['prefixTrip maps?', 'prefix\n\nTrip maps?\n\nsuffix', 'Trip maps?\n\nTrip maps?', 'prefix\n\nOther']
      .map(value => t => t.receipt.prompt = t.source.content = t.wire.content = value)]) {
    const s = enriched('messages', change);
    assert.equal(await s.attach(), undefined, String(change)); await s.finish();
    assert.deepEqual([s.reads, s.writes], [[], []], String(change));
  }
});

test('WebChat: enriched capture requires the same ID, original, complete projection and v1 envelope', async () => {
  for (const change of [s => s.idempotencyKey = 'other', s => s.content = 'Changed',
    s => delete s.__openclaw.modelPromptProjection, s => s.__openclaw.modelPromptProjection.text = s.content,
    s => s.__openclaw.modelPromptProjection.text += 'extra', s => s.__openclaw.modelPromptProjection.version++,
    s => s.__openclaw.modelPromptProjection.unexpected = true, s => s.provenance.kind = 'internal_system']) {
    const s = enriched(); assert.ok(await s.attach()); change(s.saved); await s.finish();
    assert.deepEqual(s.writes, [], String(change));
  }
});

test('WebChat: an enriched turn cannot change provenance, receipt or original across retries', async () => {
  for (const change of [s => s.hooks.boundary(s.receipt, { ...s.ctx, inputProvenance: { kind: 'internal_system' } }),
    s => s.hooks.boundary(s.receipt, { ...s.ctx, turnTainted: true }),
    s => s.hooks.boundary({ ...s.receipt, prompt: 'New prepend\n\nTrip maps?' }, s.ctx),
    s => s.hooks.check({ ...s.build, prompt: 'Other', currentUserMessage: 'Other' }, s.ctx),
    s => s.source.idempotencyKey = 'new-turn',
    s => s.source.content = s.wire.content = 'Other prefix\n\nTrip maps?']) {
    const s = enriched(); assert.ok(await s.attach()); change(s);
    assert.equal(await s.attach(), undefined, String(change));
    await s.finish();
    assert.equal(s.reads.length, 1);
    assert.deepEqual(s.writes, []);
  }
});

test('Dream #0 is explicit background, not a learned memory or permission', async () => {
  const { formatUnified } = await import('../current-cards.js');
  const r = {scope:{},expiresAt:1,memories:[],mentions:[],cards:{soul:{identity:[{foundation:'A paper maker'}]},
    person:{theme_01:[{foundation:'Weather: <snow>'}]},relationship:{nature:reading('Collaborators')}}};
  const text = formatUnified(r, []);
  assert.match(text,/owner-authored starting descriptions or display edits/);
  assert.match(text,/not memories/);
  assert.match(text,/owner description\)/);
  assert.match(text,/A paper maker/);
  assert.ok(!text.includes('<snow>'));
  assert.match(text,/Collaborators/);
  for (const item of [{foundation:'x',tentative:'y'}, {foundation:''}, {foundation:'x\ny'}, {foundation:'x'.repeat(801)}]) {
    r.cards.soul.identity = [item];
    assert.equal(formatUnified(r,[]),undefined);
  }
  r.cards.soul = {theme_01:[{foundation:'Edited theme'}]};
  assert.match(formatUnified(r,[]),/Edited theme/);
  r.cards.soul = {unknown:[{foundation:'Not a valid slot'}]};
  assert.equal(formatUnified(r,[]),undefined);
  r.cards.soul = {};
  r.mentions = [{label:'Other',person:r.cards.person,relationship:{}}];
  assert.equal(formatUnified(r,[]),undefined);
});
