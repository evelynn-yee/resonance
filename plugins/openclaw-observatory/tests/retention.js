// Invoked only by scripts/test-openclaw in an isolated, empty environment.
// Real SDK transcript and Lossless engine. No Gateway, model or live session.
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { setRuntimeConfigSnapshot } from "openclaw/plugin-sdk/runtime-config-snapshot";
import { resolveStorePath, upsertSessionEntry } from "openclaw/plugin-sdk/session-store-runtime";
import { appendSessionTranscriptMessagesByIdentity as append,
  readVisibleSessionTranscriptMessageEntries as visible } from "openclaw/plugin-sdk/session-transcript-runtime";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { getGlobalHookRunner } from "openclaw/plugin-sdk/plugin-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import { snapshot } from "./snapshot.js";
import { unifiedHooks } from "../linked.js";
import { host, request } from "./support.js";

const { HOME, OPENCLAW_STATE_DIR, LOSSLESS_ROOT } = process.env;
assert.equal(resolve(".."), HOME);
assert.equal(OPENCLAW_STATE_DIR, join(HOME, "state"));
assert.equal(JSON.parse(readFileSync(join(LOSSLESS_ROOT, "package.json"))).version, "1.3.0");
const { default: lossless } = await import(join(LOSSLESS_ROOT, "dist/index.js"));
assert.equal(lossless.id, "lossless-claw");
setRuntimeConfigSnapshot({});
const databasePath = join(HOME, "retention.sqlite");
const ignored = "agent:rook:dashboard:00000000-0000-4000-8000-000000000002";
let factory;
const noop = () => {};
lossless.register({
  id: lossless.id, config: {}, runtime: { config: { current: () => ({}) } },
  pluginConfig: { databasePath, ignoreSessionPatterns: [ignored],
    freshTailCount: 2, leafChunkTokens: 1600, leafMinFanout: 2 },
  logger: { info: noop, debug: noop, warn: noop, error: console.error },
  registerContextEngine(id, fn) { assert.equal(id, lossless.id); factory = fn; },
  registerCommand: noop, registerTool: noop, on: noop,
});
const engine = await factory();
const stage = process.argv[2];
assert.ok(["write", "compact", "resume"].includes(stage));
const contains = (object, marker) => JSON.stringify(object).includes(marker);
const unifiedMarkers = ["amber-standing-canary", "pine-memory-canary", "cedar-mention-canary"];
const markers = [...unifiedMarkers, "Observatory ·"];
function clean(object) {
  for (const marker of markers) assert.ok(!contains(object, marker), "retained: " + marker);
}

// Exercise the actual SDK hook lifetime with synthetic WebChat metadata.
async function prepare(ctx, history) {
  const input = "visible-canary: how shall we fold it?";
  const writes = [], reads = [];
  const hooks = unifiedHooks("studio", ({ cue, observer, sender }) => {
    reads.push(cue);
    return { scope: { observer, sender }, expiresAt: Date.now() + 900, binding: "c".repeat(64),
      cards: { soul: { values: [{ tentative: unifiedMarkers[0] }] }, person: {}, relationship: { closeness: [{ tentative: "echo-canary" }] } },
      memories: [{ kind: "interpretation", value: unifiedMarkers[1] }],
      mentions: [{ label: "Nell", person: { context: [{ tentative: unifiedMarkers[2] }] }, relationship: {} }] };
  }, { capture: true, observe: data => writes.push(data) });
  const typedHooks = [["before_prompt_build", hooks.check], ["before_model_request", hooks.attach],
    ["agent_end", hooks.end]].map(([hookName, handler]) => ({ hookName, handler, pluginId: "observatory" }));
  initializeGlobalHookRunner({ hooks: [], plugins: [{ id: "observatory" }], typedHooks });
  try {
    const built = await build({ ctx, prompt: input, messages: history, developerInstructions: "Policy." });
    assert.equal(built.prompt, input);
    const event = request(input, ctx);
    const source = { ...event.messages[0], timestamp: Date.now() };
    event.messages = [...history, source];
    event.payload.messages.splice(1, 0, ...history.map(({role, content}) => ({role, content})));
    const runner = getGlobalHookRunner();
    for (let pass = 0; pass < 2; pass++) {
      if (pass) {
        event.messages.push({ role: "assistant", content: "Tool call" }, { role: "toolResult", content: "Tool output" });
        event.payload.messages.push({ role: "assistant", content: "Tool call" }, { role: "tool", content: "Tool output" });
      }
      const before = snapshot(event);
      assert.deepStrictEqual(event, before);
      const result = await runner.runBeforeModelRequest(event, ctx);
      assert.deepStrictEqual(event, before);
      clean([built, event]);
      const outgoing = result.payload.messages.findLast(m => m.role === "user").content;
      assert.ok(outgoing.endsWith(input));
      assert.ok(!JSON.stringify(result).includes("c".repeat(64)));
      for (const marker of [...unifiedMarkers, "echo-canary"]) assert.equal(outgoing.split(marker).length, 2);
      for (const marker of unifiedMarkers) assert.equal(JSON.stringify(result.payload).split(marker).length, 2);
      if (pass) assert.deepEqual(result.payload.messages.slice(-2), event.payload.messages.slice(-2));
    }
    assert.deepEqual(reads, [input, input]);
    assert.deepEqual(writes, []);
    await runner.runAgentEnd({ success: true, messages: [...event.messages, {role: "assistant", content: "echo-canary"}] }, ctx);
    assert.equal(writes.length, 1);
    assert.equal(writes[0].text, input);
    assert.equal(writes[0].binding, "c".repeat(64));
    clean(writes);
    return source;
  } finally {
    resetGlobalHookRunner();
  }
}

async function scenario(excluded) {
  const ctx = host();
  if (excluded) {
    ctx.sessionKey = ignored;
    ctx.sessionId = "00000000-0000-4000-8000-000000000002";
  }
  const { sessionKey, sessionId } = ctx;
  const storePath = resolveStorePath(undefined, { agentId: "rook" });
  assert.ok(storePath.startsWith(OPENCLAW_STATE_DIR + "/"));
  const sessionTarget = { sessionKey, sessionId, storePath, agentId: "rook" };
  const session = { sessionKey, sessionId, sessionTarget };
  if (stage === "write") {
    await upsertSessionEntry({ ...sessionTarget, entry: { sessionId, updatedAt: Date.now(), chatType: "direct" } });
    const first = await prepare(ctx, []);
    // Deliberately repeat one card marker in a visible assistant reply.
    const messages = [first, ...Array.from({ length: 23 }, (_, i) => ({
      role: i % 2 ? "user" : "assistant", timestamp: first.timestamp + i + 1,
      content: (i ? "" : "echo-canary ") + i + " " + "fold the violet paper into a bird. ".repeat(10),
    }))];
    await append({ ...sessionTarget, messages: messages.map(message => ({ message })) });
    const result = await engine.ingest({ ...session, message: first });
    assert.equal(result.ingested, !excluded);
  }
  const rows = await visible(sessionTarget);
  assert.equal(rows.length, 24);
  clean(rows);
  const controls = ["visible-canary", "echo-canary"];
  for (const value of controls) assert.ok(contains(rows, value));
  if (excluded) return;
  const assemble = async () => (await engine.assemble({ ...session, messages: [],
    availableTools: new Set(), prompt: "Again?", tokenBudget: 12000 })).messages;
  const history = await assemble();
  clean(history);
  for (const value of controls) assert.ok(contains(history, value));
  if (stage === "compact") {
    let calls = 0;
    const summarize = async text => {
      calls++;
      clean(text);
      return "Paper craft: " + controls.filter(value => text.includes(value)).join(" ");
    };
    const result = await engine.compact({ ...session, tokenBudget: 1400, force: true,
      reason: "manual", legacyParams: { summarize }, runtimeContext: { summarize } });
    assert.ok(result.compacted && calls > 0);
    const after = await assemble();
    assert.ok(after.length < history.length);
    clean(after);
  }
  if (stage !== "write") await prepare(ctx, history);
}

try {
  await scenario(false);
  await scenario(true);
  const db = new DatabaseSync(databasePath, { readOnly: true });
  try {
    const rows = table => db.prepare("SELECT * FROM " + table).all();
    assert.equal(rows("conversations").length, 1);
    assert.ok(!contains(rows("conversations"), ignored));
    assert.equal(rows("messages").length, 24);
    for (const table of ["messages", "message_parts", "summaries", "pending_summary_nodes"]) {
      clean(rows(table));
    }
    if (stage !== "write") {
      assert.ok(rows("summaries").length >= 1);
      assert.ok(contains(rows("summaries"), "echo-canary"));
    }
  } finally {
    db.close();
  }
  console.log(`Lossless retention · ${stage} passed: notebook, visible echo and excluded session`);
} finally {
  await engine.dispose();
}
