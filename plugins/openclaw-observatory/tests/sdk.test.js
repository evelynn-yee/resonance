import test from "node:test";
import assert from "node:assert/strict";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { getGlobalHookRunner } from "openclaw/plugin-sdk/plugin-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import plugin from "../index.js";
import { createServer } from "node:http";
import { join } from "node:path";
import { syntheticRead } from "../fixture.js";
import { mkdtempSync, rmdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { host, audience, request } from "./support.js";

const dir = mkdtempSync(join(tmpdir(), "obs-sdk-"));
const socket = join(dir, "test.sock");
let mode = "ok";
const server = createServer(async (req, res) => {
  let body = "";
  for await (const chunk of req) body += chunk;
  const scope = JSON.parse(body);
  if (mode === "stall") return;
  if (mode === "redirect") return res.writeHead(302, { Location: "/other" }).end();
  res.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  if (mode === "malformed") return res.end("{");
  if (mode === "oversized") return res.end(" ".repeat(4097));
  const cards = { person: syntheticRead(scope).cards.person };
  if (mode === "extra") cards.soul = "Out of scope";
  res.end(JSON.stringify({ scope, expiresAt: Date.now() + 950, cards }));
});
test.before(async () => {
  await new Promise(resolve => server.listen(socket, resolve));
  process.env.OBSERVATORY_REHEARSAL_SOCKET = socket;
  process.env.OBSERVATORY_REHEARSAL_TOKEN = "b".repeat(64);
});
test.after(async () => {
  await new Promise(resolve => server.close(resolve));
  rmdirSync(dir);
});

function register(pluginConfig) {
  const hooks = [];
  plugin.register({ pluginConfig, registerHook(hookName, handler) {
    hooks.push({ pluginId: plugin.id, hookName, handler });
  }, on(hookName, handler, opts) {
    hooks.push({ pluginId: plugin.id, hookName, handler, ...opts });
  } });
  return hooks;
}

test("off by default; synthetic modes register only preflight and request hooks", () => {
  for (const config of [undefined, {}, { mode: "off" }, { mode: "live" },
    { mode: "synthetic-identity", instance: "studio", discord: "all" }, { mode: "synthetic", discord: "direct" },
    { mode: "synthetic-identity" }, { mode: "synthetic-identity", instance: "" },
    { mode: "synthetic-active", instance: "studio" }, { mode: "synthetic", capture: true }]) assert.deepEqual(register(config), []);
  for (const config of [{ mode: "synthetic" }, { mode: "synthetic-active" }, { mode: "synthetic-identity", instance: "studio" }]) {
    assert.deepEqual(register(config).map(h => h.hookName), ["before_prompt_build", "before_model_request"]);
  }
});

test("episodes require an explicit unified capture configuration", () => {
  const base = { mode: "unified", instance: "studio", episodes: true };
  for (const config of [base, { ...base, capture: false }, { ...base, capture: true, episodes: "true" },
    { ...base, mode: "synthetic-identity", capture: true }, { mode: "synthetic", episodes: true }]) {
    assert.equal(plugin.configSchema.safeParse(config).success, false);
    assert.deepEqual(register(config), []);
  }
  assert.equal(plugin.configSchema.safeParse({ ...base, capture: true }).success, true);
});

test("retired modes fail schema validation and register no hooks, even with reader credentials", t => {
  process.env.OBSERVATORY_LINK_SOCKET = socket;
  process.env.OBSERVATORY_LINK_TOKEN = "a".repeat(64);
  t.after(() => {
    delete process.env.OBSERVATORY_LINK_SOCKET;
    delete process.env.OBSERVATORY_LINK_TOKEN;
  });
  const reviewedProfile = { agentId: "rook", directives: ["Use plain paper."] };
  for (const mode of ["linked", "cards"]) {
    for (const extra of [{}, { capture: true }, { reviewedProfile }]) {
      const config = { mode, instance: "studio", ...extra };
      assert.equal(plugin.configSchema.safeParse(config).success, false, mode);
      assert.deepEqual(register(config), []);
    }
  }
  const config = { mode: "unified", instance: "studio" };
  assert.equal(plugin.configSchema.safeParse(config).success, true);
  assert.deepEqual(register({ mode: "unified" }), []);
  delete process.env.OBSERVATORY_LINK_TOKEN;
  // Rehearsal credentials must never supply a missing notebook reader.
  assert.deepEqual(register(config), []);
  assert.deepEqual(register({ ...config, reviewedProfile }).map(h => h.hookName), ["agent:bootstrap"]);
});

function setup(t, withAudience = true) {
  const typedHooks = register({ mode: "synthetic" });
  const check = typedHooks[0].handler;
  if (withAudience) typedHooks[0].handler = (event, ctx) => check(event, { ...ctx, ...audience() });
  initializeGlobalHookRunner({ typedHooks });
  t.after(() => resetGlobalHookRunner());
  return getGlobalHookRunner();
}

test("SDK prompt stays clean; request without audience proof gets nothing", async t => {
  const runner = setup(t, false);
  const { prompt } = await build({ ctx: host(), messages: [], prompt: "What now?",
    developerInstructions: "Policy." });
  assert.equal(prompt, "What now?");
  assert.equal(await runner.runBeforeModelRequest(request(), host()), undefined);
});

test("SDK request replacement is copy-on-write, not a transcript or policy change", async t => {
  const runner = setup(t);
  const event = request();
  const saved = structuredClone(event);
  const ctx = { ...host(), ...audience() };
  const preflight = async change => {
    const built = await build({ ctx: { ...host(), ...change }, messages: [],
      prompt: "What now?", developerInstructions: "Policy." });
    assert.equal(built.prompt, "What now?");
    assert.equal(built.developerInstructions, "Policy.");
  };
  for (let i = 0; i < 2; i++) {
    await preflight();
    const { payload } = await runner.runBeforeModelRequest(event, ctx);
    assert.deepEqual(event, saved);
    assert.deepEqual(payload.messages[0], saved.payload.messages[0]);
    assert.equal(payload.messages.at(-1).content.split("playful question").length, 2);
    assert.ok(payload.messages.at(-1).content.endsWith("What now?"));
    assert.equal(await runner.runBeforeModelRequest(event, ctx), undefined);
  }
  for (const change of [{ modelProviderId: "fallback" }, { senderId: "other" },
    { sessionId: "new" }, { trigger: "heartbeat" }]) {
    await preflight();
    assert.equal(await runner.runBeforeModelRequest(event, { ...ctx, ...change }), undefined);
  }
  for (const turnTainted of [true, undefined]) {
    await preflight({ turnTainted });
    assert.equal(await runner.runBeforeModelRequest(event, ctx), undefined);
  }
});


test("socket errors and broader-than-granted replies omit context without cached fallback", async t => {
  const runner = setup(t);
  t.after(() => { mode = "ok"; });
  for (mode of ["ok", "extra", "redirect", "malformed", "oversized", "stall"]) {
    await build({ ctx: host(), messages: [], prompt: "What now?", developerInstructions: "Policy." });
    const out = await runner.runBeforeModelRequest(request(), { ...host(), ...audience() });
    assert.equal(Boolean(out?.payload), mode === "ok", mode);
  }
});

test("unified: only the model request hook gets the bounded read budget plus validation time", t => {
  process.env.OBSERVATORY_LINK_SOCKET = socket;
  process.env.OBSERVATORY_LINK_TOKEN = "a".repeat(64);
  t.after(() => {
    delete process.env.OBSERVATORY_LINK_SOCKET;
    delete process.env.OBSERVATORY_LINK_TOKEN;
  });
  const config = { mode: "unified", instance: "studio" };
  for (const readTimeoutMs of [0, -1, 2001, 100.5, "1500"]) {
    assert.deepEqual(register({ ...config, readTimeoutMs }), []);
  }
  for (const [settings, budget] of [[{}, 1500], [{ readTimeoutMs: 2000 }, 2000]]) {
    const hooks = register({ ...config, ...settings });
    assert.deepEqual(hooks.map(h => h.hookName).sort(),
      ["agent_end", "before_model_request", "before_prompt_build", "llm_input"]);
    const [build, request] = hooks;
    assert.equal(build.timeoutMs, 500);
    assert.equal(request.timeoutMs, budget + 200);
  }
  assert.equal(register({ mode: "synthetic" })[1].timeoutMs, 500);
});

test("unified registration: two private sockets, exact 64 KiB boundary, explicit capture only", async t => {
  const calls = [], capture = join(dir, "capture.sock"), linked = join(dir, "linked.sock");
  let bytes = 65536, lifetime = 900, stall = false;
  async function listen(path, write) {
    const server = createServer(async (req, res) => {
      let body = "";
      for await (const chunk of req) body += chunk;
      const data = JSON.parse(body);
      calls.push({ write, method: req.method, path: req.url, auth: req.headers.authorization, data });
      if (stall && !write) return;
      res.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      if (write) return res.end(JSON.stringify({ accepted: true }));
      const { observer, sender } = data;
      const reply = JSON.stringify({ scope: { observer, sender }, expiresAt: Date.now() + lifetime, binding: "c".repeat(64),
        cards: null, memories: [{ kind: "interpretation", value: "Map paper" }], mentions: [] });
      res.end(reply.padEnd(bytes));
    });
    await new Promise(resolve => server.listen(path, resolve));
    t.after(() => new Promise(resolve => server.close(resolve)));
  }
  await listen(linked, false);
  await listen(capture, true);
  const env = { OBSERVATORY_LINK_SOCKET: linked, OBSERVATORY_LINK_TOKEN: "a".repeat(64),
    OBSERVATORY_CAPTURE_SOCKET: capture, OBSERVATORY_CAPTURE_TOKEN: "b".repeat(64) };
  Object.assign(process.env, env);
  t.after(() => { for (const key of Object.keys(env)) delete process.env[key]; });
  assert.deepEqual(register({ mode: "synthetic-identity", instance: "studio", capture: true }), []);
  const ctx = { agentId: "rook", sessionKey: "agent:rook:main", sessionId: "page", runId: "run", trigger: "user",
    channel: "webchat", messageProvider: "webchat", turnTainted: false, hookInvocation: { assertActive() {} } };
  const event = request("Where next?");
  event.messages[0].__openclaw = { senderId: "kit", senderIdentity: { type: "profile", id: "kit" },
    requesterOrigin: { sessionKey: ctx.sessionKey, chatType: "direct", messageProvider: "webchat", operatorProfileId: "kit" } };
  async function run(config, tail = []) {
    const [check, attach, end] = register({ mode: "unified", instance: "studio", ...config });
    check.handler({ prompt: "Where next?" }, ctx);
    const result = await attach.handler(event, ctx);
    await end.handler({ success: true, messages: [...event.messages, ...tail] }, ctx);
    return result;
  }
  assert.match((await run({})).payload.messages.at(-1).content, /Map paper/);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].path, "/local/v1/linked");
  assert.equal(calls[0].auth, "Bearer " + env.OBSERVATORY_LINK_TOKEN);
  assert.equal(calls[0].data.cue, "Where next?");
  bytes++;
  assert.equal(await run({ capture: true }), undefined);
  assert.equal(calls.length, 2); // Oversize: no binding, no observation.
  bytes--;
  const result = await run({ capture: true });
  assert.ok(result && !JSON.stringify(result).includes("c".repeat(64)));
  assert.equal(calls.length, 4);
  assert.equal(calls[3].method, "POST");
  assert.equal(calls[3].path, "/local/v1/observe");
  assert.equal(calls[3].auth, "Bearer " + env.OBSERVATORY_CAPTURE_TOKEN);
  assert.equal(calls[3].data.text, "Where next?");
  assert.equal(calls[3].data.binding, "c".repeat(64));
  assert.deepEqual(Object.keys(calls[3].data).sort(), ["binding", "event", "observer", "sender", "text"]);
  for (const bad of [{ OBSERVATORY_CAPTURE_SOCKET: linked }, { OBSERVATORY_CAPTURE_TOKEN: "bad" },
    { OBSERVATORY_CAPTURE_TOKEN: env.OBSERVATORY_LINK_TOKEN }, { OBSERVATORY_CAPTURE_SOCKET: "" }]) {
    Object.assign(process.env, env, bad);
    assert.ok(await run({ capture: true }));
  }
  assert.equal(calls.filter(c => c.write).length, 1);

  Object.assign(process.env, env);
  const deadlines = t.mock.method(AbortSignal, "timeout"); // Call through to real UDS deadlines.
  assert.ok(await run({ capture: true }));
  assert.ok(await run({ capture: true, readTimeoutMs: 2000 }));
  assert.deepEqual(deadlines.mock.calls.map(c => c.arguments[0]), [1500, 300, 2000, 300]);
  const episodes = { capture: true, episodes: true };
  assert.ok(await run(episodes)); // A missing reply cannot become a human-only observation.
  assert.equal(calls.at(-1).write, false);
  assert.ok(await run(episodes, [{ role: "assistant", content: "Fold the map.", stopReason: "stop" }]));
  const last = calls.at(-1);
  assert.equal(last.path, "/local/v1/observe");
  assert.equal(last.auth, "Bearer " + env.OBSERVATORY_CAPTURE_TOKEN);
  assert.match(last.data.thread, /^[a-f0-9]{64}$/);
  assert.deepEqual(last.data, { ...calls[3].data, thread: last.data.thread, reply: "Fold the map." });
  lifetime = 3000; // A longer wait never grants a longer lifetime.
  assert.equal(await run({ capture: true, readTimeoutMs: 2000 }), undefined);
  stall = true;
  assert.equal(await run({ capture: true, readTimeoutMs: 50 }), undefined);
  assert.equal(deadlines.mock.calls.at(-1).arguments[0], 50);
  assert.equal(calls.filter(c => c.write).length, 4);
});
