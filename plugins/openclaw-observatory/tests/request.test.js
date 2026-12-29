import test from "node:test";
import assert from "node:assert/strict";
import { makeHooks } from "../reader.js";
import { rehearsal, syntheticRead } from "../fixture.js";
import { turn, request } from "./support.js";

test("denied request shapes consume preflight without a card read", () => {
  let reads = 0;
  const hooks = makeHooks(rehearsal, () => { reads++; });
  for (const mutate of [
    e => { e.requestKind = "compaction"; },
    e => { e.requestKind = "side_question"; },
    e => { e.requestKind = "unknown"; },
    e => { e.runtime = "cli"; },
    e => { e.provider = "fallback"; },
    e => { e.model = "different"; },
    e => { e.payload.model = "different"; },
    e => { e.payload.store = true; },
    e => { e.payload.previous_response_id = "thread"; },
    e => { e.payload.messages.push({ role: "tool", content: "result" }); },
    e => { e.payload.messages.at(-1).content = "other"; },
    e => { e.messages[0].__openclaw.senderIsOwner = false; },
    e => { e.messages[0].__openclaw.modelPromptProjection = { version: 1, text: "old" }; },
    e => { e.messages[0].provenance.kind = "inter_session"; },
    e => { e.contextSpans = [{}]; },
  ]) {
    const event = request();
    mutate(event);
    hooks.check({}, turn());
    assert.equal(hooks.attach(event, turn()), undefined);
    assert.equal(hooks.attach(request(), turn()), undefined);
  }
  assert.equal(reads, 0);
});

test("missing, stale, invalidated and unrelated preflights cannot authorize a read", () => {
  let now = 0, reads = 0;
  const hooks = makeHooks(rehearsal, scope => { reads++; return syntheticRead(scope); }, () => now);
  const send = (ctx = turn()) => hooks.attach(request(), ctx);
  assert.equal(send(), undefined);
  hooks.check({}, turn());
  assert.equal(send({ ...turn(), runId: "different" }), undefined);
  now += 5000;
  assert.equal(send(), undefined);
  for (const change of [{ turnTainted: true }, { hookInvocation: undefined },
    { memoryAudience: undefined }, { trigger: "cron" }, { turnTainted: undefined }]) {
    hooks.check({}, turn());
    hooks.check({}, { ...turn(), ...change });
    assert.equal(send(), undefined);
  }
  hooks.check({}, turn());
  assert.equal(send({ ...turn(), assertMemoryAudienceCurrent() { throw Error(); } }), undefined);
  assert.equal(reads, 0);
});

test("request-only reads reflect corrections and denial without carrying the prompt", () => {
  let cards = { person: "first" };
  const scopes = [];
  const hooks = makeHooks(rehearsal, scope => {
    scopes.push(scope);
    return cards && { scope, cards, expiresAt: Date.now() + 1000 };
  });
  function send() {
    hooks.check({}, turn());
    return hooks.attach(request(), turn())?.payload.messages.at(-1).content;
  }
  assert.match(send(), /first/);
  cards = { person: "second" };
  const next = send();
  assert.match(next, /second/);
  assert.doesNotMatch(next, /first/);
  cards = null;
  assert.equal(send(), undefined);
  assert.deepEqual(scopes, Array(3).fill({ ...rehearsal, purpose: "synthetic_request_v1" }));
});

test("no partial card on invalid, expired, over-budget or mismatched reads", () => {
  for (const bad of [
    { expiresAt: Date.now() - 1 }, { cards: { person: "x\ny" } },
    { cards: { unexpected: "value" } }, { cards: { person: "x".repeat(401) } },
    { cards: { person: "月".repeat(350), soul: "月".repeat(350) } },
    { scope: { ...rehearsal, purpose: "synthetic_prompt_v1" } },
    { scope: { ...rehearsal, purpose: "synthetic_request_v1", senderId: "other" } },
  ]) {
    const hooks = makeHooks(rehearsal, scope => ({ ...syntheticRead(scope), ...bad }));
    hooks.check({}, turn());
    assert.equal(hooks.attach(request(), turn()), undefined);
  }
});

test("audience withdrawn during card read prevents release", () => {
  const ctx = turn();
  let checks = 0;
  ctx.assertMemoryAudienceCurrent = () => { if (++checks > 1) throw Error("revoked"); };
  const hooks = makeHooks(rehearsal, syntheticRead);
  hooks.check({}, turn());
  assert.equal(hooks.attach(request(), ctx), undefined);
  assert.equal(checks, 2);
});

test("superseded, expired and withdrawn async reads are not reusable", async () => {
  for (const change of ["superseded", "expired", "withdrawn", "steered", "failure"]) {
    let now = 0, reply;
    const hooks = makeHooks(rehearsal, scope => new Promise((resolve, reject) => {
      reply = () => change === "failure" ? reject(Error()) : resolve(syntheticRead(scope));
    }), () => now);
    const ctx = turn();
    hooks.check({}, ctx);
    const event = request();
    const result = hooks.attach(event, ctx);
    if (change === "steered") Object.assign(event, request("Different turn"));
    assert.equal(hooks.attach(request(), ctx), undefined);
    if (change === "superseded") hooks.check({}, { ...ctx, turnTainted: true });
    if (change === "expired") now = 5000;
    if (change === "withdrawn") ctx.assertMemoryAudienceCurrent = () => { throw Error(); };
    reply();
    assert.equal(await result, undefined);
    assert.equal(hooks.attach(request(), ctx), undefined);
  }
});
