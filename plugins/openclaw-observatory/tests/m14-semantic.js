// Run only from the isolated scripts/test-openclaw copy. Substitute the
// embedding transport, not indexing, SQLite, ranking, or the Observatory hook.
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { unifiedHooks } from '../linked.js';

const { HOME, OPENCLAW_ROOT, OPENCLAW_STATE_DIR } = process.env;
assert.equal(HOME, resolve('../vectors'));
assert.equal(OPENCLAW_STATE_DIR, join(HOME, 'state'));
assert.equal(JSON.parse(readFileSync(join(OPENCLAW_ROOT, 'package.json'))).version, '2026.12.14');
const { MemoryIndexManager, closeAllMemoryIndexManagers: close } =
  await import(join(OPENCLAW_ROOT, 'dist/extensions/memory-core/manager-runtime.js'));
const workspace = join(HOME, 'workspace');
mkdirSync(workspace);
mkdirSync(join(workspace, 'memory'));
const notes = ['Marigold petals in the sunlight.', 'An ocean liner docks tomorrow.'];
const paths = ['MEMORY.md', 'memory/ships.md'];
paths.forEach((p, i) => writeFileSync(join(workspace, p), notes[i]));
const cfg = { agents: { defaults: { workspace, memorySearch: {
  enabled: true, provider: 'openai', model: 'synthetic-model', fallback: 'none', sources: ['memory'],
  sync: { watch: false, onSessionStart: false, onSearch: false }, query: { hybrid: { enabled: true } },
} } } };
const vector = input => /flower|Marigold/i.test(input) ? [1, 0, 0, 0] : [0, 1, 0, 0];
const sent = [];
async function open() {
  const manager = await MemoryIndexManager.get({ cfg, agentId: 'main', runInBackgroundContext: fn => fn() });
  assert.equal(manager.workspaceDir, workspace);
  assert.ok(manager.settings.store.databasePath.startsWith(OPENCLAW_STATE_DIR + '/'));
  manager.createConfiguredEmbeddingProvider = async () => ({ requestedProvider: 'openai', provider: {
    id: 'openai', model: 'synthetic-model',
    embed: async text => { sent.push(text); return vector(text); },
    embedBatch: async texts => { sent.push(...texts); return texts.map(vector); },
  } });
  return manager;
}
async function check(manager) {
  const options = { minScore: 0.5, maxResults: 2 };
  for (const [i, cue] of ['flower', 'vessel'].entries()) {
    const hits = await manager.search(cue, options);
    assert.equal(hits.length, 1);
    assert.equal(hits[0].snippet, notes[i]);
    assert.equal(hits[0].path, paths[i]);
    assert.equal(hits[0].vectorScore, 1);
    assert.equal(hits[0].textScore, 0);
    assert.deepEqual(await manager.search(cue, { ...options, lexicalOnly: true }), []);
  }
  assert.equal((await manager.statusAsync()).files, 2);
}
const prompt = 'Which flower?', sessionKey = 'agent:main:main';
const ctx = { agentId: 'main', sessionKey, sessionId: 'page', runId: 'turn', trigger: 'user',
  channel: 'webchat', messageProvider: 'webchat', turnTainted: false, hookInvocation: { assertActive() {} } };
const source = { role: 'user', content: prompt, provenance: { kind: 'external_user' }, __openclaw: {
  senderId: 'reader', senderIdentity: { type: 'profile', id: 'reader' }, requesterOrigin: {
    operatorProfileId: 'reader', sessionKey, messageProvider: 'webchat', chatType: 'direct' } } };
const marker = 'Copper observatory canary';
try {
  const manager = await open();
  await manager.sync({ force: true, reason: 'manual' });
  await check(manager);
  const hooks = unifiedHooks('studio', async ({ observer, sender, cue }) => {
    assert.equal(cue, prompt);
    await check(manager);
    return { scope: { observer, sender }, expiresAt: Date.now() + 900, memories: [], mentions: [],
      cards: { soul: { values: [{ tentative: marker }] }, person: {}, relationship: {} } };
  });
  hooks.check({ prompt }, ctx);
  const event = { runtime: 'embedded', requestKind: 'turn', provider: 'paper', model: 'bird', messages: [source],
    payload: { messages: [{ role: 'user', content: prompt }], model: 'bird', stream: true } };
  const before = structuredClone(event);
  assert.ok((await hooks.attach(event, ctx)).payload.messages[0].content.includes(marker));
  assert.deepEqual(event, before);
  await check(manager);
  await close();
  await check(await open());
  assert.ok(sent.includes('flower') && sent.includes('vessel'));
  assert.ok(sent.every(input => !input.includes(marker)));
  paths.forEach((p, i) => assert.equal(readFileSync(join(workspace, p), 'utf8'), notes[i]));
  console.log('M14 memory-core: two nonlexical vector controls before, during, after dispatch and on reopen passed');
} finally { await close(); }
