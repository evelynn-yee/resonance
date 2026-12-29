import test from "node:test";
import assert from "node:assert/strict";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { getGlobalHookRunner } from "openclaw/plugin-sdk/plugin-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import plugin from "../index.js";
import { routes } from "../active.js";
import { host, audience, request } from "./support.js";

// The SDK and socket are real. Channel facts and audience are simulated only.
function setup(t) {
  const typedHooks = [];
  plugin.register({ pluginConfig: { mode: "synthetic-active" }, on(hookName, handler, opts) {
    typedHooks.push({ pluginId: plugin.id, hookName, handler, ...opts });
  } });
  assert.equal(typedHooks.length, 2);
  const check = typedHooks[0].handler;
  const grant = ctx => ({ ...audience(), memoryAudience: { kind: "owner-private", agentId: ctx.agentId } });
  typedHooks[0].handler = (event, ctx) => check(event, { ...ctx, ...grant(ctx) });
  initializeGlobalHookRunner({ typedHooks });
  t.after(() => resetGlobalHookRunner());
  const runner = getGlobalHookRunner();
  let run = 0;
  return async (index, text, history = [], wrongOrigin = false) => {
    const route = routes[index], id = route.senderId;
    const provenance = id === "kit" ? { kind: "external_user" } :
      { kind: "inter_session", sourceSessionKey: routes[index === 1 ? 2 : 1].sessionKey };
    const ctx = { ...host(), ...route, inputProvenance: provenance, runId: `turn-${++run}`,
      channelContext: { sender: { id }, chat: { id, type: "direct" } } };
    const event = request(text);
    const source = (role, content) => role === "user" ? { role, content, provenance,
      __openclaw: { senderIsOwner: id === "kit" } } : { role, content };
    event.messages = [...history.map(([role, content]) => source(role, content)), source("user", text)];
    if (wrongOrigin) event.messages.at(-1).provenance = { kind: "external_user" };
    event.payload.messages.splice(1, 0, ...history.map(([role, content]) => ({ role, content })));
    const before = structuredClone(event);
    const built = await build({ ctx, prompt: text, messages: event.messages.slice(0, -1), developerInstructions: "Policy." });
    assert.equal(built.prompt, text);
    const result = await runner.runBeforeModelRequest(event, { ...ctx, ...grant(ctx) });
    assert.deepEqual(event, before);
    assert.equal(await runner.runBeforeModelRequest(event, { ...ctx, ...grant(ctx) }), undefined);
    const content = result?.payload.messages.at(-1).content;
    if (content) assert.ok(content.endsWith("\n\n" + text));
    return content?.slice(0, -text.length - 2);
  };
}

test("same utterance, two agent perspectives; partner changes independently of mentions", async t => {
  const send = setup(t);
  const message = "Ask Kit, Finch or KIT again.";
  for (const [idx, me, peer] of [[1, "rook", "owl"], [2, "owl", "rook"]]) {
    const memory = await send(idx, message);
    assert.ok(memory?.includes(`${me}-${peer}-interaction`), memory ?? "no context");
    assert.ok(memory.includes(`Perspective: local-${me}`));
    assert.ok(memory.includes(`(local-${peer})`));
    assert.ok(memory.includes("(local-kit)"));
    for (const field of ["preferences", "interaction", "boundaries"]) {
      assert.equal(memory.split(`${me}-kit-${field}`).length, 2);
      assert.ok(!memory.includes(`${peer}-kit-${field}`));
    }
    assert.doesNotMatch(memory, /fern|Wren|Blue|Finch/);
    assert.equal(await send(idx, message, [], true), undefined);
  }
  for (const idx of [0, 3]) {
    const memory = await send(idx, "Hello.");
    assert.ok(memory.includes(`${routes[idx].agentId}-kit-interaction`));
    assert.doesNotMatch(memory, /Mention/);
  }
});

test("identity and reviewed aliases are local, ambiguous matches abstain, mentions fade", async t => {
  const send = setup(t);
  assert.match(await send(1, "Ask STAR   BIRD."), /rook-kit-preferences/);
  assert.doesNotMatch(await send(2, "Ask Wren."), /kit-preferences/);
  assert.match(await send(2, "Ask Kite."), /owl-kit-preferences/);
  assert.doesNotMatch(await send(1, "Ask Blue, not the kitten."), /Mention/);
  const exchange = [["user", "A question?"], ["assistant", "Let's ask Wren."]];
  assert.match(await send(1, "Okay.", exchange), /rook-kit-interaction/);
  assert.match(await send(1, "Okay.", [["user", "Ask Finch."], ["assistant", "Sure."]]), /rook-kit-interaction/);
  assert.doesNotMatch(await send(1, "Next.", [...exchange, ["user", "OK"], ["assistant", "Moving on."]]), /Mention/);
  assert.doesNotMatch(await send(1, "Continue.", [["tool", "Ask Kit."]]), /Mention/);
  assert.doesNotMatch(await send(1, "Continue.", [["assistant", "Observatory · Kit"]]), /Mention/);
});
