import test from "node:test";
import assert from "node:assert/strict";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import plugin from "../index.js";
import { host, audience } from "./support.js";

function register(pluginConfig) {
  const hooks = [];
  plugin.register({ pluginConfig, on(hookName, handler, opts) {
    hooks.push({ pluginId: plugin.id, hookName, handler, ...opts });
  } });
  return hooks;
}

test("default off; no tool, collection, configuration override or lifecycle listener", () => {
  for (const config of [undefined, {}, { mode: "off" }, { mode: "live" },
    { mode: "synthetic", capture: true }]) assert.deepEqual(register(config), []);
  assert.deepEqual(register({ mode: "synthetic" }).map(h => h.hookName), ["before_prompt_build"]);
});

function prepare(t, withAudience) {
  const [hook] = register({ mode: "synthetic" });
  const handle = hook.handler;
  // The SDK requires an actual session to mint authority. Substitute only that
  // part in the positive rehearsal, after the harness constructs its context.
  if (withAudience) hook.handler = (event, ctx) => handle(event, { ...ctx, ...audience() });
  initializeGlobalHookRunner({ typedHooks: [hook] });
  t.after(() => resetGlobalHookRunner());
  return (messages, ctx = host()) => build({
    ctx, messages, prompt: "What now?", developerInstructions: "Existing policy.",
  });
}

test("real SDK prompt assembly without audience proof omits context", async t => {
  const prompt = prepare(t, false);
  assert.equal((await prompt([])).prompt, "What now?");
});

test("SDK rebuilds across a simulated summary, preserving policy, input and history", async t => {
  const prompt = prepare(t, true);
  const history = [{ role: "user", content: "Start the play." }];
  const summary = [{ role: "user", content: "Summary: a play began." }];
  for (const messages of [history, summary, summary, []]) {
    const saved = structuredClone(messages);
    const result = await prompt(messages);
    assert.deepEqual(saved, messages);
    assert.equal(result.developerInstructions, "Existing policy.");
    const { start, end } = result.promptInputRange;
    assert.equal(result.prompt.slice(start, end), "What now?");
    assert.equal(result.prompt.split("clockwork moon").length - 1, 1);
  }
  for (const change of [{ modelProviderId: "fallback" }, { senderId: "other" },
    { sessionId: "new" }, { trigger: "heartbeat" }]) {
    assert.equal((await prompt(summary, { ...host(), ...change })).prompt, "What now?");
  }
});
