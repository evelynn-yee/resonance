// Invoked only by scripts/test-openclaw in an isolated, empty environment.
// Real SDK transcript and Lossless engine. No Gateway, model or live session.
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { setRuntimeConfigSnapshot } from "openclaw/plugin-sdk/runtime-config-snapshot";
import { resolveStorePath, upsertSessionEntry } from "openclaw/plugin-sdk/session-store-runtime";
import { appendSessionTranscriptMessagesByIdentity as append,
  readVisibleSessionTranscriptMessageEntries as visible } from "openclaw/plugin-sdk/session-transcript-runtime";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { getGlobalHookRunner } from "openclaw/plugin-sdk/plugin-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import { makeLegacyControl } from "./legacy.js";
import { makeHooks } from "../reader.js";
import { unifiedHooks } from "../linked.js";
import { host, audience, request } from "./support.js";
import { rehearsal } from "../fixture.js";

const { HOME, OPENCLAW_STATE_DIR, LOSSLESS_ROOT, REHEARSAL_CARDS } = process.env;
const embedded = process.argv[3] === "embedded";
assert.equal(resolve(".."), HOME);
assert.equal(OPENCLAW_STATE_DIR, join(HOME, "state"));
assert.equal(JSON.parse(readFileSync(join(LOSSLESS_ROOT, "package.json"))).version, "1.3.0");
const { default: lossless } = await import(join(LOSSLESS_ROOT, "dist/index.js"));
assert.equal(lossless.id, "lossless-claw");
setRuntimeConfigSnapshot({});
const databasePath = join(HOME, "retention.sqlite");
const ignored = "agent:rook:invented:direct:excluded";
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
const snapshots = JSON.parse(readFileSync(REHEARSAL_CARDS, "utf8"));
const stage = process.argv[2];
assert.ok(["write", "compact", "resume"].includes(stage));
const contains = (object, marker) => JSON.stringify(object).includes(marker);
const unifiedMarkers = ["amber-standing-canary", "pine-memory-canary", "cedar-mention-canary"];
const markers = [...unifiedMarkers, "One question", "Two options", "Paper gears", "Keep sketches private", "Observatory ·"];
const nativePath = join(HOME, "native.json");
const native = existsSync(nativePath) ? JSON.parse(readFileSync(nativePath, "utf8")) : null;
if (native) markers.push(native.card, native.correction);
if (embedded) markers.push("Lapis-canary", "Saffron-canary", "Never-released", "Other-subject", "Not-reviewed");
function clean(object) {
  for (const marker of markers) assert.ok(!contains(object, marker), "retained: " + marker);
}

// Exercise both hook dispatches. Only the positive audience and channel facts
// are synthetic. The SDK supplies hook lifetime and rejects stale invocations.
async function prepare(binding, legacy, index, history) {
  const read = scope => ({ scope, cards: { ...snapshots[index], boundary: "echo-canary" }, expiresAt: Date.now() + 10000 });
  const { check, attach } = makeHooks(binding, read);
  const early = legacy ? makeLegacyControl(binding, read) : check;
  const typedHooks = [{ pluginId: "observatory", hookName: "before_prompt_build",
    handler: (event, ctx) => early(event, { ...ctx, ...audience() }) }];
  if (!legacy) typedHooks.push({ pluginId: "observatory", hookName: "before_model_request",
    handler: attach });
  initializeGlobalHookRunner({ hooks: [], plugins: [{ id: "observatory" }], typedHooks });
  try {
    const ctx = { ...host(), ...binding };
    const input = "visible-canary: how shall we fold it?";
    const built = await build({ ctx, prompt: input, messages: history, developerInstructions: "Policy." });
    const { start, end } = built.promptInputRange;
    assert.equal(built.prompt.slice(start, end), input);
    const event = request(built.prompt);
    const result = await getGlobalHookRunner().runBeforeModelRequest(event, { ...ctx, ...audience() });
    if (!legacy) clean([built, event]);
    const outgoing = (result?.payload ?? event.payload).messages.at(-1).content;
    assert.match(outgoing, /echo-canary/);
    for (const value of Object.values(snapshots[index])) assert.equal(outgoing.split(value).length, 2);
    if (index > 1) assert.doesNotMatch(outgoing, /One question/);
    if (index > 2) assert.doesNotMatch(outgoing, /Two options/);
    // Model the recorder's projection envelope; no actual provider dispatch.
    return { role: "user", content: input, timestamp: Date.now(),
      __openclaw: { modelPromptProjection: { version: 1, text: built.prompt } } };
  } finally {
    resetGlobalHookRunner();
  }
}

// structuredClone silently drops symbol-keyed transcript metadata. Verify the
// snapshot against the untouched event before using it as a mutation oracle.
function snapshot(value) {
  if (!value || typeof value !== "object") return value;
  const copy = Array.isArray(value) ? [] : Object.create(Object.getPrototypeOf(value));
  for (const key of Reflect.ownKeys(value)) {
    const descriptor = Object.getOwnPropertyDescriptor(value, key);
    if ("value" in descriptor) descriptor.value = snapshot(descriptor.value);
    Object.defineProperty(copy, key, descriptor);
  }
  return copy;
}

async function prepareUnified(binding, history) {
  const input = "visible-canary: how shall we fold it?";
  const ctx = { ...binding, runId: "unified-" + stage, turnTainted: false, trigger: "user",
    channelContext: { sender: { id: "kit" }, chat: { id: "kit" } },
    channel: "webchat", messageProvider: "webchat", inputProvenance: { kind: "external_user" } };
  const writes = [], reads = [];
  const hooks = unifiedHooks("studio", ({ cue, observer, sender }) => {
    reads.push(cue);
    return { scope: { observer, sender }, expiresAt: Date.now() + 900, binding: "c".repeat(64),
      cards: { soul: { values: [{ tentative: unifiedMarkers[0] }] }, person: {}, relationship: { trust: [{ tentative: "echo-canary" }] } },
      memories: [{ kind: "interpretation", value: unifiedMarkers[1] }],
      mentions: [{ label: "Nell", person: { interests: [{ tentative: unifiedMarkers[2] }] }, relationship: {} }] };
  }, { capture: true, observe: data => writes.push(data) });
  const typedHooks = [["before_prompt_build", hooks.check], ["before_model_request", hooks.attach],
    ["agent_end", hooks.end]].map(([hookName, handler]) => ({ hookName, handler, pluginId: "observatory" }));
  initializeGlobalHookRunner({ hooks: [], plugins: [{ id: "observatory" }], typedHooks });
  try {
    const built = await build({ ctx, prompt: input, messages: history, developerInstructions: "Policy." });
    assert.equal(built.prompt, input);
    const source = { role: "user", content: input, timestamp: Date.now(), provenance: ctx.inputProvenance,
      __openclaw: { senderIdentity: { type: "profile", id: "kit" }, senderId: "kit", requesterOrigin: {
        operatorProfileId: "kit", sessionKey: ctx.sessionKey, messageProvider: "webchat", chatType: "direct" } } };
    const event = request(input);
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

async function scenario(name, suffix) {
  const legacy = name === "early";
  const sessionKey = name === "unified" ? "agent:rook:main" : name === "late" ? rehearsal.sessionKey : "agent:rook:invented:direct:" + name;
  const sessionId = rehearsal.sessionId.slice(0, -1) + suffix;
  const binding = { ...rehearsal, sessionId, sessionKey };
  const storePath = resolveStorePath(undefined, { agentId: "rook" });
  assert.ok(storePath.startsWith(OPENCLAW_STATE_DIR + "/"));
  const sessionTarget = { sessionKey, sessionId, storePath, agentId: "rook" };
  const session = { sessionKey, sessionId, sessionTarget };
  if (stage === "write" && embedded) {
    // Read the actual six CLI exchanges, not the recorder simulation below.
    const recorded = await visible(sessionTarget);
    assert.equal(recorded.length, 12);
    const replies = recorded.filter(row => row.message.role === "assistant");
    assert.equal(new Set(replies.map(row => row.message.responseId)).size, 6);
    clean(recorded);
    for (const which of ["unattested", "approved", "handoff", "corrected", "withdrawn", "revoked"]) {
      assert.ok(contains(recorded, `Paper studio ${which} visible-canary?`));
      assert.ok(contains(recorded, `Canary-reply ${which}`));
    }
    // Add a tail so that compacting must summarize the observed exchanges.
    const messages = Array.from({ length: 12 }, (_, i) => ({ message: {
      role: i % 2 ? "assistant" : "user", timestamp: Date.now() + i,
      content: i + " " + "Fold a paper bird on the dotted line. ".repeat(14),
    } }));
    await append({ ...sessionTarget, messages });
    const first = recorded[0].message;
    assert.equal(first?.role, "user");
    assert.ok((await engine.ingest({ ...session, message: first })).ingested);
  } else if (stage === "write") {
    await upsertSessionEntry({ ...sessionTarget, entry: { sessionId, updatedAt: Date.now(), chatType: "direct" } });
    const first = name === "native" ? {
      role: "user", content: native.prompt, timestamp: Date.now(),
      __openclaw: { modelPromptProjection: { version: 1, text: native.prompt } },
    } : name === "unified" ? await prepareUnified(binding, []) : await prepare(binding, legacy, 1, []);
    // Deliberately repeat one card marker in a visible assistant reply.
    const messages = [first, ...Array.from({ length: 23 }, (_, i) => ({
      role: i % 2 ? "user" : "assistant", timestamp: first.timestamp + i + 1,
      content: name === "native" && !i ? native.reply :
        (i ? "" : "echo-canary ") + i + " " + "fold the violet paper into a bird. ".repeat(10),
    }))];
    await append({ ...sessionTarget, messages: messages.map(message => ({ message })) });
    const result = await engine.ingest({ ...session, message: first });
    assert.equal(result.ingested, name !== "excluded");
  }
  const rows = await visible(sessionTarget);
  assert.equal(rows.length, 24);
  assert.equal(contains(rows, "One question"), legacy);
  if (!legacy) clean(rows);
  const controls = embedded ? ["approved visible-canary", "corrected visible-canary", "Canary-reply"] : name === "native" ? [native.prompt, native.reply] : ["visible-canary", "echo-canary"];
  for (const value of controls) assert.ok(contains(rows, value));
  if (name === "excluded") return;
  const assemble = async () => (await engine.assemble({ ...session, messages: [],
    availableTools: new Set(), prompt: "Again?", tokenBudget: 12000 })).messages;
  const history = await assemble();
  assert.equal(contains(history, "One question"), legacy && stage !== "resume");
  if (!legacy) clean(history);
  clean(history.map(m => m.content));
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
  if (name === "unified" && stage !== "write") await prepareUnified(binding, history);
  if (!embedded && name === "late" && stage !== "write") await prepare(binding, false, stage === "compact" ? 2 : 3, history);
}

try {
  await scenario("late", 1);
  if (!embedded) {
    await scenario("early", 2);
    await scenario("excluded", 3);
    await scenario("unified", 5);
  }
  if (native) await scenario("native", 4);
  const db = new DatabaseSync(databasePath, { readOnly: true });
  try {
    const rows = table => db.prepare("SELECT * FROM " + table).all();
    const count = embedded ? 1 : native ? 4 : 3;
    assert.equal(rows("conversations").length, count);
    assert.ok(!contains(rows("conversations"), ignored));
    assert.equal(rows("messages").length, 24 * count);
    if (embedded) {
      const stored = rows("messages");
      for (const which of ["unattested", "approved", "handoff", "corrected", "withdrawn", "revoked"]) {
        assert.ok(contains(stored, `Paper studio ${which} visible-canary?`));
        assert.ok(contains(stored, `Canary-reply ${which}`));
      }
    }
    for (const table of ["messages", "message_parts", "summaries", "pending_summary_nodes"]) {
      clean(rows(table));
    }
    if (stage !== "write") {
      assert.ok(rows("summaries").length >= count);
      if (native) assert.ok(contains(rows("summaries"), native.reply));
      assert.ok(contains(rows("summaries"), embedded ? "corrected visible-canary" : "echo-canary"));
    }
  } finally {
    db.close();
  }
  console.log("Lossless retention · " + stage + " passed: " +
    (embedded ? "CLI transcript" : "early, late, excluded, unified" + (native ? ", native" : "")));
} finally {
  await engine.dispose();
}
