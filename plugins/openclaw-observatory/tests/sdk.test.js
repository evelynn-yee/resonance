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
  plugin.register({ pluginConfig, on(hookName, handler, opts) {
    hooks.push({ pluginId: plugin.id, hookName, handler, ...opts });
  } });
  return hooks;
}

test("off by default; only a preflight and request hook; no capture", () => {
  for (const config of [undefined, {}, { mode: "off" }, { mode: "live" },
    { mode: "synthetic-identity", instance: "studio", discord: "all" }, { mode: "synthetic", discord: "direct" },
    { mode: "synthetic-identity" }, { mode: "synthetic-identity", instance: "" },
    { mode: "synthetic-active", instance: "studio" }, { mode: "synthetic", capture: true }]) assert.deepEqual(register(config), []);
  assert.deepEqual(register({ mode: "synthetic-identity", instance: "studio" }).map(h => h.hookName),
    ["before_prompt_build", "before_model_request"]);
  assert.deepEqual(register({ mode: "synthetic" }).map(h => h.hookName), ["before_prompt_build", "before_model_request"]);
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
