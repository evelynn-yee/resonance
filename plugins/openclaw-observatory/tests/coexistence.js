// scripts/test-openclaw only. Real SDK and plugin entries, synthetic embedded
// event transport and local data. No Gateway, model, external service or profile.
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { createServer } from 'node:http';
import { DatabaseSync } from 'node:sqlite';
import { setRuntimeConfigSnapshot } from 'openclaw/plugin-sdk/runtime-config-snapshot';
import * as sessions from 'openclaw/plugin-sdk/session-store-runtime';
import { appendSessionTranscriptMessagesByIdentity as append,
  readVisibleSessionTranscriptMessageEntries as visible } from 'openclaw/plugin-sdk/session-transcript-runtime';
import { initializeGlobalHookRunner, resetGlobalHookRunner } from 'openclaw/plugin-sdk/hook-runtime';
import { getGlobalHookRunner } from 'openclaw/plugin-sdk/plugin-runtime';
import { resolveAgentHarnessBeforePromptBuildResult as build } from 'openclaw/plugin-sdk/agent-harness-runtime';
import { registerMemoryCapability } from 'openclaw/plugin-sdk/memory-host-core';
import { getActiveMemoryProvider } from 'openclaw/plugin-sdk/memory-host-search';
import adapter from '../index.js';
import { snapshot } from './snapshot.js';

const { HOME, OPENCLAW_STATE_DIR, OPENCLAW_ROOT, LOSSLESS_ROOT } = process.env;
assert.equal(HOME, resolve('../coexistence'));
assert.equal(OPENCLAW_STATE_DIR, join(HOME, 'state'));
const version = root => JSON.parse(readFileSync(join(root, 'package.json'))).version;
assert.equal(version(OPENCLAW_ROOT), '2026.12.14');
assert.equal(version(LOSSLESS_ROOT), '1.3.0');
const workspace = join(HOME, 'workspace');
mkdirSync(workspace, { mode: 0o700 });
const approved = 'Workspace-approved: prefer paper.', denied = 'Workspace-excluded: prefer resin.';
const profile = join(workspace, 'USER.md'), note = join(workspace, 'MEMORY.md');
const activeText = 'Marigold-memory: fold towards the sun.';
writeFileSync(profile, approved + '\n' + denied);
writeFileSync(note, activeText);
mkdirSync(join(workspace, 'memory'));
writeFileSync(join(workspace, 'memory', 'ships.md'), 'A liner arrives at the harbour.');
const agentId = 'rook', sessionKey = 'agent:rook:main';
const activeConfig = { enabled: true, agents: [agentId], mode: 'escalate', toolsAllow: ['memory_search'] };
const slot = 'paper-memory';
const memorySearch = { enabled: true, provider: 'test-offline', model: 'paper-vectors', fallback: 'none',
  sources: ['memory'], sync: { watch: false, onSessionStart: false, onSearch: false },
  query: { hybrid: { enabled: true } } };
const config = { agents: { defaults: { workspace, memorySearch }, entries: { [agentId]: { workspace } } },
  plugins: { slots: { memory: slot, contextEngine: 'lossless-claw' },
    entries: { 'active-memory': { enabled: true, config: activeConfig } } } };
setRuntimeConfigSnapshot(config);
const { default: active } = await import(join(OPENCLAW_ROOT, 'dist/extensions/active-memory/index.js'));
const { default: lossless } = await import(join(LOSSLESS_ROOT, 'dist/index.js'));
assert.equal(active.id, 'active-memory'); assert.equal(lossless.id, 'lossless-claw');
const storePath = sessions.resolveStorePath(undefined, { agentId });
assert.ok(storePath.startsWith(OPENCLAW_STATE_DIR + '/'));
const databasePath = join(HOME, 'lossless.sqlite');
const noop = () => {}, diagnostics = [];
const logger = { debug: text => diagnostics.push(text), info: noop, warn: text => diagnostics.push(text), error: console.error };
const runtime = { config: { current: () => config }, state: { openKeyedStore: () => ({ lookup: noop }) },
  agent: { session: sessions, resolveCliBackendDispatchEligibilityAsync: async () => undefined } };
let factory;
lossless.register({ id: lossless.id, config, runtime, pluginConfig: { databasePath }, logger,
  registerContextEngine(id, fn) { assert.equal(id, lossless.id); factory = fn; },
  registerCommand: noop, registerTool: noop, on: noop });
const engine = await factory();
const sessionId = '00000000-0000-4000-8000-000000000014';
const sessionTarget = { agentId, sessionId, sessionKey, storePath };
const session = { sessionKey, sessionId, sessionTarget };
await sessions.upsertSessionEntry({ ...sessionTarget, entry: { sessionId, updatedAt: Date.now(), chatType: 'direct' } });
const historyMarker = 'Lossless-visible: a paper glider.';
const message = (role, content) => ({ role, content, timestamp: Date.now() });
const history = [message('user', historyMarker), message('assistant', 'How far?')];
async function sync(messages) {
  await append({ ...sessionTarget, messages: messages.map(message => ({ message })) });
  assert.ok((await engine.ingest({ ...session, message: messages[0] })).ingested);
  return (await engine.assemble({ ...session, messages: [], availableTools: new Set(), prompt: 'Fold?', tokenBudget: 16000 })).messages;
}
const initial = await sync(history);
assert.ok(JSON.stringify(initial).includes(historyMarker));

// Installed memory-core indexer with a fixture-only vector factory. No
// credentials, fallback, watchers, downloads, or external embedding calls.
const { MemoryIndexManager, closeAllMemoryIndexManagers } = await import(
  join(OPENCLAW_ROOT, 'dist/extensions/memory-core/manager-runtime.js'));
const manager = await MemoryIndexManager.get({ cfg: config, agentId, runInBackgroundContext: fn => fn() });
assert.equal(manager.workspaceDir, workspace);
assert.ok(manager.settings.store.databasePath.startsWith(OPENCLAW_STATE_DIR + '/'));
const searches = [], embedded = [];
function vector(value) {
  embedded.push(value);
  return /flower|marigold/i.test(value) ? [1, 0, 0, 0] : [0, 1, 0, 0];
}
assert.equal(typeof manager.createConfiguredEmbeddingProvider, 'function');
manager.createConfiguredEmbeddingProvider = async () => ({ requestedProvider: memorySearch.provider,
  provider: { id: memorySearch.provider, model: memorySearch.model, embed: async q => vector(q),
    embedBatch: async texts => texts.map(vector) } });
await manager.sync({ force: true, reason: 'manual' });
assert.ok(embedded.some(s => s.includes(activeText)) && embedded.some(s => s.includes('harbour')));
// The native slot adapter attaches synthetic trigger eligibility; it does not
// decide which files match. SDK caller revalidation and both searches are real.
registerMemoryCapability(slot, { recallToolNames: ['memory_search'], providerRuntime: {
  async open({ context, agentId: who }) {
    assert.equal(who, agentId); context.assertCurrent();
    return { provider: { capabilities: { sources: ['memory'], pagination: false, candidates: ['trigger'], projectFilter: false },
      async search({ query, lexicalOnly }) {
        searches.push({ query, lexicalOnly });
        const rows = await manager.search(query, { lexicalOnly, minScore: lexicalOnly ? 0 : 0.5, maxResults: 2 });
        return { hits: rows.map(({ path, snippet, score }) => ({ reference: { providerId: slot, id: path },
          excerpt: snippet, score, source: 'memory', ...(path === 'MEMORY.md' ?
            { automaticRecall: { eligible: true, triggers: 'marigold' } } : {}) })) };
      }, async candidates() { return { hits: [] }; }, get: noop, health: noop, close: noop } };
  },
} });
async function semantic() {
  const { provider, error } = await getActiveMemoryProvider({ cfg: config, agentId,
    context: { authority: { kind: 'session', sessionId, sessionKey, sandboxed: false }, assertCurrent: noop } });
  assert.ok(provider, error);
  try {
    assert.equal((await provider.search({ query: 'flower', lexicalOnly: true })).hits.length, 0);
    const { hits } = await provider.search({ query: 'flower' });
    assert.equal(hits.length, 1);
    assert.equal(hits[0].reference.id, 'MEMORY.md');
    assert.ok(hits[0].excerpt.includes(activeText));
  } finally { await provider.close(); }
}
await semantic();

const reads = [], writes = [], servers = [];
const binding = 'e'.repeat(64);
const field = tentative => [{ tentative }];
const cards = { soul: { self_understanding: field('Amber-soul'), theme_15: field('Amber-theme') },
  person: { preferences: field('Indigo-person ' + '紙'.repeat(245) + ' unless wet.') },
  relationship: { boundaries: field('Cedar-boundary'), closeness: field('Cedar-closeness') } };
for (const [kind, card] of Object.entries(cards)) {
  for (let i = 1; i <= 15; i++) card['theme_' + String(i).padStart(2, '0')] ??= field(`Theme-canary-${kind}-${i}`);
}
const optional = 'Tentative-optional', mention = 'Hazel-mention';
const markers = ['Observatory ·', 'Amber-soul', 'Indigo-person', 'Cedar-boundary', 'Amber-theme', 'Theme-canary', 'Cedar-closeness', optional, mention, binding];
function clean(value) {
  const json = JSON.stringify(value);
  for (const marker of markers) assert.ok(!json.includes(marker), 'retained ' + marker);
}
let failed = false, revoked = false;
async function socket(write) {
  const path = join(HOME, write ? 'writer.sock' : 'reader.sock');
  const token = (write ? 'a' : 'b').repeat(64);
  const prefix = write ? 'OBSERVATORY_CAPTURE' : 'OBSERVATORY_LINK';
  process.env[prefix + '_SOCKET'] = path; process.env[prefix + '_TOKEN'] = token;
  const server = createServer(async (req, res) => {
    assert.equal(req.headers.authorization, 'Bearer ' + token);
    assert.equal(req.url, write ? '/local/v1/observe' : '/local/v1/linked');
    let body = ''; for await (const chunk of req) body += chunk;
    const data = JSON.parse(body);
    (write ? writes : reads).push(data);
    const { observer, sender } = data;
    res.writeHead(failed ? 503 : 200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    const scope = { observer, sender }, expiresAt = Date.now() + 900;
    const reply = revoked ? { scope, expiresAt, cards: null, memories: [], mentions: [] } :
      { scope, expiresAt, binding, cards, memories: [{ kind: 'interpretation', value: optional }],
        mentions: [{ label: 'Leaf', person: { context: field(mention) }, relationship: {} }] };
    res.end(JSON.stringify(write ? { accepted: true } : reply));
  });
  await new Promise(resolve => server.listen(path, resolve)); servers.push(server);
}
await socket(false); await socket(true);
const order = [];
function register(enabled) {
  const typedHooks = [];
  const on = pluginId => (hookName, handler, options) => typedHooks.push({ pluginId, hookName, ...options,
    handler(event, ctx) { order.push(pluginId + ':' + hookName); return handler(event, ctx); } });
  // Register Active Memory first: hook phase, not registration order, wins.
  active.register({ id: active.id, config, runtime, logger, pluginConfig: activeConfig, on: on(active.id), registerCommand: noop });
  let bootstrap;
  adapter.register({ on: on(adapter.id), registerHook(name, fn) { assert.equal(name, 'agent:bootstrap'); bootstrap = fn; },
    pluginConfig: enabled ? { mode: 'unified', instance: 'studio', capture: true, episodes: true,
      reviewedProfile: { agentId, directives: [approved] } } : { mode: 'off' } });
  assert.equal(typedHooks.some(h => h.pluginId === adapter.id), enabled);
  const context = { agentId, workspaceDir: workspace,
    bootstrapFiles: [{ name: 'USER.md', path: profile, content: readFileSync(profile, 'utf8') }] };
  bootstrap?.({ type: 'agent', action: 'bootstrap', context });
  const policy = context.bootstrapFiles[0].content;
  assert.equal(policy, enabled ? approved : approved + '\n' + denied);
  resetGlobalHookRunner();
  initializeGlobalHookRunner({ hooks: [], plugins: [{ id: adapter.id }, { id: active.id }], typedHooks });
  return { runner: getGlobalHookRunner(), policy };
}
const ctx = { agentId, sessionKey, sessionId, trigger: 'user', channel: 'webchat', messageProvider: 'webchat',
  senderId: 'kit', channelContext: { sender: { id: 'kit' } }, turnTainted: false, modelProviderId: 'paper', modelId: 'bird' };
const toolAuthority = { fingerprint: 'paper-tools', activeToolNames: () => ['memory_search'], assertActive: noop };
const source = (content, idempotencyKey) => ({ ...message('user', content), idempotencyKey, provenance: { kind: 'external_user' },
  __openclaw: { senderIdentity: { type: 'profile', id: 'kit' }, senderId: 'kit', requesterOrigin: {
    operatorProfileId: 'kit', sessionKey, messageProvider: 'webchat', chatType: 'direct' } } });

const installed = register(true);
async function run(label, { enabled = true, trigger = false, tools = false, retry = false,
    reset = false, fail = false, revoke = false, prior = initial, fresh = false } = {}) {
  const { runner, policy } = enabled ? installed : register(false);
  const input = trigger ? 'Fold a marigold for the window?' : 'Fold a kite for the window?';
  const host = { ...ctx, runId: label, sessionId: fresh ? '00000000-0000-4000-8000-000000000015' : sessionId };
  order.length = 0;
  const before = reads.length, written = writes.length;
  const built = await build({ ctx: host, prompt: input, messages: prior, developerInstructions: policy, toolAuthority });
  assert.equal(built.developerInstructions, policy);
  assert.equal(built.prompt.slice(built.promptInputRange.start, built.promptInputRange.end), input);
  assert.ok(built.prompt.includes(trigger ? activeText : 'intentionally skipped deep recall'), JSON.stringify(diagnostics));
  assert.equal(built.prompt.split('<active_memory_plugin>').length, 2);
  clean(built);
  if (enabled) assert.deepEqual(order, ['observatory:before_prompt_build', 'active-memory:before_prompt_build']);
  const prompt = '[Tue 2001-01-02 15:04 UTC] ' + built.prompt;
  const model = { provider: 'paper', model: 'bird' };
  // Embedded fires the observer without waiting for it. Do not introduce
  // an artificial await before the actual request gate.
  const notification = runner.runLlmInput({ ...model, runId: label, sessionId: host.sessionId,
    prompt, historyMessages: prior, systemPrompt: policy, imagesCount: 0 }, host);
  const user = source(prompt, label);
  const event = { runtime: 'embedded', requestKind: 'turn', ...model, messages: [...prior, user],
    payload: { model: model.model, store: false, messages: [message('system', policy),
      ...prior.map(({ role, content }) => ({ role, content })), { role: 'user', content: prompt }] } };
  const rounds = 1 + Number(tools) + Number(retry);
  for (let i = 0; i < rounds; i++) {
    if (tools && i === 1) {
      const call = { role: 'assistant', stopReason: 'toolUse', content: [{ type: 'toolCall', id: 't1', name: 'memory_search', arguments: {} }] };
      event.messages.push(call, { role: 'toolResult', toolCallId: 't1', content: 'Tool-only-canary' });
      event.payload.messages.push(call, { role: 'tool', content: 'Tool-only-canary' });
    }
    failed = fail && i === 0;
    revoked = revoke && i > 0;
    const copy = snapshot(event);
    assert.deepEqual(event, copy);
    const result = await runner.runBeforeModelRequest(event, reset ? { ...host, sessionId: 'reset' } : host);
    await notification;
    assert.deepEqual(event, copy); clean(event);
    if (!enabled || reset || failed || revoked) { assert.equal(result, undefined); continue; }
    assert.ok(result, JSON.stringify(order));
    const wire = result.payload.messages, projected = wire.findLast(m => m.role === 'user').content;
    assert.ok(projected.endsWith('\n\n' + prompt));
    const unchanged = snapshot(result.payload);
    unchanged.messages.findLast(m => m.role === 'user').content = prompt;
    assert.deepEqual(unchanged, event.payload);
    assert.deepEqual(JSON.parse(projected.split('\nEnd of Observatory cards.')[0].split('\n').at(-1)), cards);
    for (const marker of ['Soul — Who you are', 'Person — Who they are', 'Relationship — Who you are together',
      '<active_memory_plugin>', approved, optional, mention, input]) {
      assert.equal(JSON.stringify(wire).split(marker).length, 2, marker);
    }
    assert.equal(JSON.stringify(wire).includes(historyMarker), !fresh);
    assert.ok(!JSON.stringify(wire).includes(binding));
  }
  failed = revoked = false;
  const saved = source(input, label);
  saved.__openclaw.modelPromptProjection = { version: 1, text: built.prompt };
  const answer = message('assistant', 'Fold the top edge down.');
  await runner.runAgentEnd({ runId: label, success: true, messages: [...prior, saved, ...event.messages.slice(prior.length + 1), answer] }, host);
  assert.equal(reads.length - before, enabled && !reset ? rounds : 0);
  for (const r of reads.slice(before)) {
    assert.deepEqual(Object.keys(r).sort(), ['cue', 'observer', 'sender']); assert.equal(r.cue, input);
  }
  assert.equal(writes.length - written, enabled && !reset && !fail && !revoke ? 1 : 0, label);
  for (const w of writes.slice(written)) {
    assert.equal(w.text, input); assert.equal(w.reply, answer.content); assert.equal(w.binding, binding);
    assert.deepEqual(Object.keys(w).sort(), ['binding', 'event', 'observer', 'reply', 'sender', 'text', 'thread']);
  }
  if (enabled) assert.deepEqual(order.slice(2, 4), ['observatory:llm_input', 'observatory:before_model_request']);
  return [saved, answer];
}
try {
  await run('ordinary');
  const saved = await run('trigger', { trigger: true, tools: true, retry: true });
  await run('unavailable', { fail: true, retry: true });
  await run('revoked', { revoke: true, retry: true });
  await run('reset', { reset: true });

  const assembled = await sync(saved);
  const rows = await visible(sessionTarget);
  for (const records of [assembled, rows]) {
    clean(records); assert.ok(JSON.stringify(records).includes(historyMarker));
    assert.ok(JSON.stringify(records).includes(saved[0].content));
  }
  assert.ok(JSON.stringify(rows).includes(activeText)); // Early context persists as projection metadata.
  assert.ok(JSON.stringify(assembled).includes(activeText));
  assert.ok(!JSON.stringify(assembled.map(m => m.content)).includes(activeText));
  await run('resume', { prior: assembled });
  assert.equal(writes[0].thread, writes.at(-1).thread);
  await run('fresh', { fresh: true, prior: [] });
  assert.notEqual(writes[0].thread, writes.at(-1).thread);
  await run('off', { enabled: false, trigger: true });
  assert.ok(searches.filter(s => s.lexicalOnly && s.query.includes('marigold')).length >= 2);
  await semantic(); clean([searches, embedded]);
  const db = new DatabaseSync(databasePath, { readOnly: true });
  try {
    for (const table of ['messages', 'message_parts']) {
      const stored = db.prepare('SELECT * FROM ' + table).all();
      assert.ok(stored.length); clean(stored);
    }
  } finally { db.close(); }
  assert.equal(readFileSync(profile, 'utf8'), approved + '\n' + denied);
  assert.equal(readFileSync(note, 'utf8'), activeText);
  console.log(`SDK coexistence: ${reads.length} reads, ${writes.length} episodes; Active Memory skip/trigger, Lossless history, workspace and MemoryIndexManager (synthetic vectors) passed`);
} finally {
  resetGlobalHookRunner();
  for (const server of servers) await new Promise(resolve => server.close(resolve));
  await closeAllMemoryIndexManagers();
  await engine.dispose();
}
