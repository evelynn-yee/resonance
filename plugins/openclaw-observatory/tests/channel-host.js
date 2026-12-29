// Version-pinned test host, not a Gateway or an SDK promise of a public registry loader.
import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setRuntimeConfigSnapshot } from "openclaw/plugin-sdk/runtime-config-snapshot";
import { getSessionEntryAsync, resolveStorePath, upsertSessionEntry } from "openclaw/plugin-sdk/session-store-runtime";
import { readVisibleSessionTranscriptMessageEntries as visible } from "openclaw/plugin-sdk/session-transcript-runtime";
import { rehearsal } from "../fixture.js";

const { HOME, OPENCLAW_ROOT, OPENCLAW_STATE_DIR, OPENCLAW_CONFIG_PATH } = process.env;
assert.equal(process.cwd(), HOME);
assert.equal(OPENCLAW_STATE_DIR, join(HOME, "state"));
assert.equal(OPENCLAW_CONFIG_PATH, join(OPENCLAW_STATE_DIR, "openclaw.json"));
const cfg = JSON.parse(readFileSync(OPENCLAW_CONFIG_PATH));
assert.match(cfg.models.providers["fixture-only"].baseUrl, /^http:\/\/127\.0\.0\.1:\d+\/v1$/);
const ownerKeys = generateKeyPairSync("ed25519");
writeFileSync(join(HOME, "owner.pub"), ownerKeys.publicKey.export({ type: "spki", format: "pem" }));
setRuntimeConfigSnapshot(cfg);
const dist = join(OPENCLAW_ROOT, "dist");
const loaders = readdirSync(dist).filter(f => /^loader-runtime-load-.*\.mjs$/.test(f) &&
  readFileSync(join(dist, f), "utf8").includes(",loadAndActivateRootPluginRegistry,"));
assert.equal(loaders.length, 1);
const { loadAndActivateRootPluginRegistry } = await import(join(dist, loaders[0]));
const registry = await loadAndActivateRootPluginRegistry({ config: cfg,
  workspaceDir: cfg.agents.defaults.workspace, throwOnLoadError: true });
const { agentId, sessionKey, sessionId } = rehearsal;
const storePath = resolveStorePath(undefined, { agentId });
assert.ok(storePath.startsWith(OPENCLAW_STATE_DIR + "/"));
// Match the reader's exact allowlisted session UUID. Seed no owner, sender or provenance.
const matched = process.argv[2] === "matched";
assert.ok(matched || ["fresh", "discord"].includes(process.argv[2]));
if (matched) {
  await upsertSessionEntry({ agentId, storePath, sessionKey, sessionId,
    entry: { sessionId, updatedAt: Date.now(), chatType: "direct" } });
}
const entry = registry.channels.find(c => c.plugin.id === "invented");
await entry.plugin.gateway.startAccount({ cfg, ownerKeys });
if (process.argv[2] === "discord") process.exit(0); // Assertions in discord-ingress.js and the socket recorder.
const cases = [[sessionKey, "Paper-heron", "Fold-one"],
  ["agent:rook:invented:direct:fern", "Paper-fox", "Fold-two"],
  ["agent:rook:invented:group:circle", "Paper-crane", "Fold-three"]];
const ids = new Set();
for (const [key, prompt, reply] of cases) {
  const target = { agentId, sessionKey: key, storePath };
  const row = await getSessionEntryAsync(target);
  assert.ok(row?.sessionId);
  ids.add(row.sessionId);
  assert.equal(row.sessionId === sessionId, matched && key === sessionKey);
  const messages = await visible({ ...target, sessionId: row.sessionId });
  assert.deepEqual(messages.map(m => m.message.role), ["user", "assistant"]);
  const history = JSON.stringify(messages);
  for (const [, text, answer] of cases) {
    assert.equal(history.includes(text), text === prompt);
    assert.equal(history.includes(answer), answer === reply);
  }
  const color = { blue: "cobalt", red: "crimson" }[process.env.PAPER_PROFILE];
  for (const word of ["cobalt", "crimson"]) {
    assert.equal(history.includes(word), word === color && key === sessionKey);
  }
  for (const marker of ["Other-subject", "Not-reviewed", "Channel-canary", "Observatory ·", process.env.OBS_TOKEN]) {
    assert.ok(!history.includes(marker), "Unexpected private content");
  }
}
assert.equal(ids.size, cases.length);
// No long-lived daemon; the enclosing test discards the entire isolated store.
process.exit(0);
