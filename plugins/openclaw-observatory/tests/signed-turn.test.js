import assert from "node:assert/strict";
import { generateKeyPairSync, sign } from "node:crypto";
import test from "node:test";
import { turn } from "./support.js";
import { noStore, signedTurn } from "./signed-turn.js";

// Unit doubles only. The separate registered-channel run exercises real hooks.
function sample() {
  const ctx = turn();
  delete ctx.inputProvenance;
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const text = "Paper-heron?";
  const bytes = Buffer.from(JSON.stringify({ accountId: "paper-stage", sender: "kit", room: "kit",
    messageId: "one", text }));
  Object.assign(ctx.channelContext.sender, { paperId: "one", paperSignature: sign(null, bytes, privateKey).toString("base64") });
  const content = '[Tue 2026-12-29 05:00 UTC] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"kit"}}\n```\n\n' + text;
  const user = { role: "user", content };
  const source = { ...user, provenance: { kind: "external_user" }, __openclaw: {
    senderIsOwner: true, senderId: "kit", transport: { channel: "invented", messageId: "one" },
    requesterOrigin: { sessionKey: ctx.sessionKey, messageProvider: "invented", accountId: "paper-stage",
      chatType: "direct", conversationId: "kit", senderId: "kit" },
  } };
  const data = { role: "user", content: "Runtime" };
  const payload = { model: ctx.modelId, stream: true, stream_options: { include_usage: true },
    max_completion_tokens: 1024, store: false, messages: [{ role: "system", content: "Policy" }, data, user] };
  const event = { runtime: "embedded", requestKind: "turn", provider: ctx.modelProviderId, model: ctx.modelId,
    payload, messages: [data, source] };
  let reads = 0;
  const hooks = signedTurn(publicKey, async scope => {
    reads++;
    return { scope, expiresAt: Date.now() + 900, cards: { person: "Unit-canary" } };
  });
  hooks.check({ prompt: text, messages: [] }, ctx);
  return { event, ctx, source, payload, attach: () => hooks.attach(event, ctx), reads: () => reads };
}

test("signed fixture rejects changed authority, request, source and route before reading", async () => {
  for (const change of [
    t => t.ctx.channelContext.sender.paperSignature = "wrong",
    t => t.ctx.turnTainted = true,
    t => t.ctx.inputProvenance = { kind: "inter_session" },
    t => t.ctx.memoryAudience.kind = "conversation",
    t => t.ctx.runId = "other-run",
    t => t.event.requestKind = "side_question",
    t => t.event.contextSpans = [{}],
    t => t.source.provenance.kind = "internal_system",
    t => t.source.__openclaw.senderIsOwner = false,
    t => t.source.__openclaw.transport.messageId = "other",
    t => t.source.__openclaw.requesterOrigin.chatType = "group",
    t => t.payload.messages.at(-1).content += " merged",
    t => t.payload.messages.at(-1).content = t.source.content = "different " + t.source.content,
    t => t.payload.tools = [],
    t => delete t.payload.store,
    t => t.payload.store = true,
  ]) {
    const t = sample();
    change(t);
    assert.equal(await t.attach(), undefined, String(change));
    assert.equal(t.reads(), 0);
  }
});

test("signed fixture rechecks after a read and never reuses a ticket", async () => {
  for (const change of [t => t.ctx.memoryAudience.kind = "conversation", t => t.payload.store = true,
    t => t.source.__openclaw.transport.messageId = "late"]) {
    const t = sample();
    const pending = t.attach();
    change(t);
    assert.equal(await pending, undefined);
    assert.equal(t.reads(), 1);
  }
  const t = sample();
  const answer = await t.attach();
  assert.match(answer.payload.messages.at(-1).content, /Unit-canary/);
  assert.doesNotMatch(JSON.stringify(t.event), /Unit-canary/);
  assert.equal(await t.attach(), undefined);
  assert.equal(t.reads(), 1);
});

test("storage policy is fixture-only and cannot mask conflicting instructions", () => {
  const { event } = sample();
  event.payload.store = true;
  assert.equal(noStore(event), undefined);
  delete event.payload.store;
  assert.equal(noStore(event).payload.store, false);
  assert.equal(noStore({ ...event, provider: "elsewhere" }), undefined);
});
