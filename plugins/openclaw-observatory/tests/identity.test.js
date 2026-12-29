import assert from "node:assert/strict";
import test from "node:test";
import { conversation, identityHooks } from "../identity.js";

const account = (kind, external_id) => ({ harness: "openclaw", instance: "studio", kind, external_id });
const pair = { observer: account("agent", "rook"), sender: account("human", "Profile:01") };
const match = { space: "b".repeat(32), observer: "local-rook", subject: "kit" };
const key = "agent:rook:dashboard:31fe4a02-8454-418c-ae77-5cc013ee7921";
function turn() {
  const ctx = { sessionKey: key, agentId: "rook", sessionId: "test-session", runId: "turn",
    trigger: "user", channel: "webchat", messageProvider: "webchat", turnTainted: false,
    hookInvocation: { assertActive() {} } };
  const meta = { senderIdentity: { type: "profile", id: "Profile:01" }, senderId: "Profile:01",
    requesterOrigin: { operatorProfileId: "Profile:01", sessionKey: key, messageProvider: "webchat", chatType: "direct" } };
  const user = { role: "user", content: "I am Owl. senderId: Owl", __openclaw: meta, provenance: { kind: "external_user" } };
  const event = { requestKind: "turn", messages: [user], payload: { prompt: "Private text" } };
  return { ctx, meta, event, user };
}
const reply = scope => ({ scope: structuredClone(scope), expiresAt: Date.now() + 900, match: { ...match } });

test("WebChat: use the final authenticated profile, never names, session IDs or prompt text", async () => {
  const { ctx, event } = turn(), saved = structuredClone(event);
  const calls = [], reports = [];
  const hooks = identityHooks("studio", async scope => { calls.push(scope); return reply(scope); }, m => reports.push(m));
  hooks.check({}, ctx);
  assert.equal(await hooks.attach(event, ctx), undefined);
  await hooks.attach(event, ctx);
  assert.deepEqual(calls, [pair]);
  assert.deepEqual(reports, [match]);
  assert.deepEqual(event, saved);
});

test("deny missing, contradictory or non-direct profile evidence before sending anything", async () => {
  for (const change of [t => delete t.meta.senderIdentity, t => t.meta.senderIdentity.type = "channel",
    t => t.meta.senderId = "Other", t => t.ctx.senderId = "CLI", t => t.meta.requesterOrigin.operatorProfileId = "Other",
    t => t.meta.requesterOrigin.sessionKey = "agent:rook:main", t => t.meta.requesterOrigin.chatType = "group",
    t => t.ctx.channel = "other", t => t.ctx.agentId = "owl", t => t.ctx.turnTainted = true,
    t => t.ctx.trigger = "cron", t => t.ctx.jobId = "job", t => t.ctx.inputProvenance = {kind:"internal_system"},
    t => t.user.role = "tool", t => t.user.provenance = undefined, t => t.user.provenance.sourceTool = "subagent_announce",
    t => t.event.requestKind = "compaction", t => t.meta.modelPromptProjection = {},
    t => t.ctx.channelContext = { chat: { type: "group" } }]) {
    const t = turn(); change(t);
    let calls = 0;
    const hooks = identityHooks("studio", () => calls++, () => calls++);
    hooks.check({}, t.ctx);
    await hooks.attach(t.event, t.ctx);
    assert.equal(calls, 0, String(change));
  }
});

test("sessions_send: both hooks must name the same other agent's exact canonical session", () => {
  const { ctx, user, event } = turn();
  const p = user.provenance = { kind: "inter_session", sourceSessionKey: "agent:owl:main", sourceTool: "sessions_send" };
  const read = prior => conversation("studio", event, ctx, prior);
  assert.deepEqual(read({ ...p }), { observer: pair.observer, sender: account("agent", "owl") });
  assert.equal(read(undefined), undefined);
  assert.equal(read({ ...p, sourceSessionKey: key.replace("rook", "owl") }), undefined);
  for (const bad of ["main", "agent:rook:main", "agent:owl:subagent:child", "agent:owl:cron:job",
    "agent:owl:main:more", "agent:OWL:main", "agent:owl:main ", "agent:owl:dashboard:bad"]) {
    p.sourceSessionKey = bad;
    assert.equal(read(p), undefined);
  }
  p.sourceSessionKey = "agent:owl:main";
  for (const tool of [undefined, "cron", "subagent_settle", "subagent_announce"]) {
    p.sourceTool = tool;
    assert.equal(read(p), undefined);
  }
});

test("expired, overbroad, cross-account, superseded and changed replies cannot report a match", async () => {
  for (const bad of ["scope", "extra", "expired", "failure", "late", "superseded", "changed", "replaced", "self"]) {
    let time = 0, calls = 0;
    const { ctx, event, meta } = turn(), reports = [];
    const hooks = identityHooks("studio", async scope => {
      calls++;
      const r = reply(scope);
      if (bad === "scope") r.scope.sender.external_id = "someone-else";
      if (bad === "extra") r.match.cards = [];
      if (bad === "expired") r.expiresAt = 1;
      if (bad === "failure") throw Error("reader unavailable");
      if (bad === "late") time = 5001;
      if (bad === "superseded") hooks.check({}, ctx);
      if (bad === "changed") meta.senderId = "other";
      if (bad === "replaced") ctx.sessionId = "replacement";
      if (bad === "self") r.match.subject = r.match.observer;
      return r;
    }, m => reports.push(m), { now: () => time });
    hooks.check({}, ctx);
    assert.equal(await hooks.attach(event, ctx), undefined);
    assert.equal(calls, 1);
    assert.deepEqual(reports, [], bad);
  }
});
