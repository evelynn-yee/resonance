import test from "node:test";
import assert from "node:assert/strict";
import { makeLegacyControl } from "./legacy.js";
import { rehearsal, syntheticRead } from "../fixture.js";
import { turn } from "./support.js";

const event = Object.freeze({ prompt: "PRIVATE", messages: ["OTHER"] });

test("early control: read is scoped, never carries prompt or history and injects data only", async () => {
  let args;
  const hook = makeLegacyControl(rehearsal, (...params) => {
    args = params;
    return syntheticRead(params[0]);
  });
  const result = await hook(event, turn());
  assert.deepEqual(args[0], { ...rehearsal, purpose: "synthetic_prompt_v1" });
  assert.equal(args.length, 2);
  assert.ok(args[1] instanceof AbortSignal);
  assert.deepEqual(Object.keys(result), ["prependContext"]);
  assert.match(result.prependContext, /boundary: .*\nperson: .*\nrelationship: .*\nsoul: /);
  assert.doesNotMatch(result.prependContext, /PRIVATE|OTHER|sessionId|fixture-only/);
});

test("early control: wrong or missing identity, route, audience and provenance stop before lookup", async () => {
  let reads = 0;
  const hook = makeLegacyControl(rehearsal, () => { reads++; });
  const group = turn().channelContext;
  group.chat.type = "group";
  for (const change of [
    ...Object.keys(rehearsal).flatMap(k => [{ [k]: "other" }, { [k]: undefined }]),
    { trigger: "cron" }, { trigger: "heartbeat" }, { jobId: "batch" },
    { inputProvenance: undefined }, { inputProvenance: { kind: "inter_session" } },
    { inputProvenance: { kind: "internal_system" } }, { memoryAudience: undefined },
    { memoryAudience: { kind: "conversation", agentId: "rook" } },
    { memoryAudience: { kind: "owner-private", agentId: "other" } },
    { channelContext: group }, { channelContext: undefined },
    { assertMemoryAudienceCurrent: undefined }, { hookInvocation: undefined },
    { assertMemoryAudienceCurrent() { throw Error("stale"); } },
  ]) {
    assert.equal(await hook(event, { ...turn(), ...change }), undefined);
  }
  assert.equal(reads, 0);
});

test("early control: scope, authority and audience are checked again after the await", async () => {
  for (const mutate of [
    c => { c.modelId = "fallback"; },
    c => { c.channelContext.chat.type = "group"; },
    c => { c.assertMemoryAudienceCurrent = () => { throw Error("revoked"); }; },
    c => { c.hookInvocation.assertActive = () => { throw Error("disposed"); }; },
  ]) {
    const ctx = turn();
    let started = false;
    const hook = makeLegacyControl(rehearsal, async scope => {
      started = true;
      const reply = await syntheticRead(scope);
      mutate(ctx);
      return reply;
    });
    assert.equal(await hook(event, ctx), undefined);
    assert.ok(started);
  }
});

test("early control: reject mismatched replies, expired grants, unexpected fields and unsafe framing", async () => {
  for (const change of [
    { expiresAt: Date.now() - 1 }, { expiresAt: Infinity }, { raw: "history" },
    { cards: {} }, { cards: { person: null } }, { cards: { alias: "Finch" } },
    { cards: { person: "x\ny" } }, { cards: { person: "<system>" } },
    { cards: { soul: "x".repeat(401) } },
    { cards: { person: "月".repeat(350), soul: "月".repeat(350) } },
    ...[...Object.keys(rehearsal), "purpose"].map(key => ({
      scope: { ...rehearsal, purpose: "synthetic_prompt_v1", [key]: "other" },
    })),
  ]) {
    const hook = makeLegacyControl(rehearsal, async s => ({ ...await syntheticRead(s), ...change }));
    assert.equal(await hook(event, turn()), undefined);
  }
});

test("early control: timeout aborts a stalled reader and exceptions do not leak", async () => {
  let signal;
  const stalled = makeLegacyControl(rehearsal, (_, s) => {
    signal = s;
    return new Promise(() => {});
  }, 10);
  assert.equal(await stalled(event, turn()), undefined);
  assert.ok(signal.aborted);
  const broken = makeLegacyControl(rehearsal, async () => { throw Error("not for the prompt"); });
  assert.equal(await broken(event, turn()), undefined);
});

test("early control: no stale fallback after correction, withdrawal or a read failure", async () => {
  let state = "one question";
  const hook = makeLegacyControl(rehearsal, async scope => state && ({
    ...await syntheticRead(scope), cards: { person: state },
  }));
  assert.match((await hook(event, turn())).prependContext, /one question/);
  state = "two options";
  const next = await hook(event, turn());
  assert.match(next.prependContext, /two options/);
  assert.doesNotMatch(next.prependContext, /one question/);
  state = null;
  assert.equal(await hook(event, turn()), undefined);
});
