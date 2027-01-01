// Isolated protocol fixture, not an actual browser or a human-authentication service.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const { HOME, OPENCLAW_CONFIG_PATH, OPENCLAW_ROOT } = process.env;
assert.equal(process.cwd(), HOME);
assert.equal(OPENCLAW_CONFIG_PATH, join(HOME, "state/openclaw.json"));
const { gateway } = JSON.parse(readFileSync(OPENCLAW_CONFIG_PATH));
const origin = `http://127.0.0.1:${gateway.port}`;
assert.deepEqual(gateway.controlUi.allowedOrigins, [origin]);
const url = origin.replace("http:", "ws:");
const dist = join(OPENCLAW_ROOT, "dist");
const { buildId, version } = JSON.parse(readFileSync(join(dist, "build-info.json")));
const WebSocket = createRequire(join(OPENCLAW_ROOT, "package.json"))("ws");
const uiClient = { id: "openclaw-control-ui", version, buildId, platform: "linux", mode: "webchat" };
const scopes = ["operator.read", "operator.write"];
const message = "Paper bird?";
const cases = [];
const newKey = () => `agent:rook:dashboard:${randomUUID()}`;

async function send(rpc, profile, kind) {
  const sessionKey = newKey();
  await rpc("chat.send", { sessionKey, message, idempotencyKey: randomUUID() });
  for (let i = 0; i < 60; i++) {
    await sleep(250);
    let result;
    try { result = await rpc("chat.history", { sessionKey }); }
    catch (err) {
      // A just-created session can still be unavailable during a history read.
      // Never repeat chat.send or treat a missing final reply as success.
      if (err.code === 'UNAVAILABLE' || /SessionMutationFactsUnavailable|Session access facts/.test(err.message)) continue;
      throw err;
    }
    if (!result.messages.some(m => m.role === "assistant")) continue;
    assert.deepEqual(result.messages.map(m => m.role), ["user", "assistant"]);
    assert.ok(JSON.stringify(result.messages[0]).includes(message));
    assert.doesNotMatch(JSON.stringify(result.messages), /paper lapwing|amber candor|indigo candor|Observatory ·/);
    assert.ok(JSON.stringify(result.messages[1]).includes("Fold-"));
    cases.push({ kind, sessionKey, profile });
    return;
  }
  throw Error("No confirmed WebChat reply");
}

async function personal(index) {
  // Simulate the authenticated side of a trusted proxy, using random fixture-only
  // identities and documentation addresses. No external IdP or incoming traffic.
  const ws = new WebSocket(url, { origin, headers: {
    "x-forwarded-host": new URL(origin).host, "x-forwarded-proto": "http",
    "x-forwarded-for": `192.0.2.${index+1}`, "x-paper-user": gateway.auth.trustedProxy.allowUsers[index],
  } });
  const pending = new Map();
  ws.on("message", data => {
    const frame = JSON.parse(data);
    if (frame.type === "res") pending.get(frame.id)?.(frame);
  });
  function request(method, params, expectedProfileId) {
    return new Promise((resolve, reject) => {
      const id = randomUUID();
      const timer = setTimeout(() => reject(Error("RPC timeout")), 15000);
      pending.set(id, res => {
        clearTimeout(timer);
        pending.delete(id);
        if (res.ok) resolve(res.payload);
        else {
          const code = /^[A-Z_]{1,48}$/.test(res.error.code) ? res.error.code : 'UNKNOWN';
          const transient = /SessionMutationFactsUnavailable|Session access facts/.test(res.error.message);
          reject(Object.assign(Error(`RPC ${method}: ${code}` + (transient ? ' Session access facts' : '')),
            { code, details: res.error.details }));
        }
      });
      ws.send(JSON.stringify({ type: "req", id, method, params, expectedProfileId }));
    });
  }
  try {
    await once(ws, "message");
    const hello = await request("connect", { minProtocol: 4, maxProtocol: 4,
      client: uiClient, role: "operator", scopes, caps: [] });
    assert.ok(hello.features.capabilities.includes("profile-binding-v1"));
    const profile = (await request("users.self", {})).profile.id;
    assert.ok(profile && profile !== "gateway-owner" && !cases.some(c => c.profile === profile));
    if (index === 1) {
      await assert.rejects(request("chat.send", { sessionKey: newKey(), message,
        idempotencyKey: randomUUID() }, cases[0].profile), err =>
        err.details?.reason === "EXPECTED_PROFILE_MISMATCH" && err.details.execution === "not_started");
    }
    await send((m, p) => request(m, p, profile), profile, "personal");
  } finally { ws.close(); }
}

// Use the pinned host's device client for authenticated password connections.
const loaders = readdirSync(dist).filter(f => /^client-[\w-]+\.mjs$/.test(f) &&
  readFileSync(join(dist, f), "utf8").includes("export{GatewayClient as t}"));
assert.equal(loaders.length, 1);
const { t: GatewayClient } = await import(join(dist, loaders[0]));
async function shared(ui) {
  let client;
  try {
    await new Promise((resolve, reject) => {
      client = new GatewayClient({ url, password: gateway.auth.password, role: "operator",
        ...(ui ? { clientName: uiClient.id, clientBuildId: buildId, mode: uiClient.mode, origin }
          : { clientName: "cli", mode: "cli" }),
        scopes: ["operator.admin", ...scopes], minProtocol: 4, maxProtocol: 4,
        onHelloOk: resolve, onConnectError: reject });
      client.start();
    });
    const rpc = (m, p = {}) => client.request(m, p, { timeoutMs: 15000 });
    const profile = (await rpc("users.self")).profile.id;
    assert.equal(profile, "gateway-owner");
    await send(rpc, profile, ui ? "owner-ui" : "owner-cli");
    if (ui) {
      const sessionKey = newKey();
      await rpc("chat.send", { sessionKey, message: "Relay paper now.", idempotencyKey: randomUUID() });
      for (let i = 0; i < 80; i++) {
        await sleep(250);
        const { messages } = await rpc("chat.history", { sessionKey });
        assert.doesNotMatch(JSON.stringify(messages), /amber candor|indigo candor|Observatory ·/);
        if (messages.at(-1)?.role === "assistant" && JSON.stringify(messages.at(-1)).includes("Fold-")) {
          assert.ok(readFileSync(join(HOME, "facts"), "utf8").split("\n").filter(Boolean).map(JSON.parse)
            .some(f => f.agent === "owl" && f.source === "inter_session" && f.sourceTool === "sessions_send" &&
              f.from === sessionKey));
          return;
        }
      }
      throw Error("Missing peer reply");
    }
    const job = await rpc("cron.add", { name: "Paper", agentId: "rook", sessionTarget: "isolated",
      schedule: { kind: "at", at: new Date(Date.now() + 3600000).toISOString() },
      payload: { kind: "agentTurn", message }, delivery: { mode: "none" } });
    try {
      await rpc("cron.run", { id: job.id, mode: "force" });
      for (let i = 0; i < 60; i++) {
        await sleep(250);
        const result = await rpc("cron.runs", { id: job.id });
        if (!result.entries.length) continue;
        assert.equal(result.entries[0].status, "ok");
        return;
      }
      throw Error("No cron result");
    } finally { await rpc("cron.remove", { id: job.id }); }
  } finally { client?.stop(); }
}

await personal(0);
await personal(1);
await shared(false);
await shared(true);
const all = readFileSync(join(HOME, "facts"), "utf8").trim().split("\n").map(s => JSON.parse(s));
const facts = all.filter(f => !f.status);
assert.equal(facts.length, 15);
if (!process.env.OBSERVATORY_LINK_SOCKET) assert.deepEqual(all.filter(f => f.status).map(f => f.status), ["unlinked", "unlinked", "linked", "linked", "linked"]
  .map(s => "Observatory identity " + s));
if (!process.env.OBSERVATORY_LINK_SOCKET) console.log("identity adapter: 2 unknown profiles, 2 owner UI turns, 1 agent turn; conflicting CLI, cron and tool skipped");
for (const { kind, sessionKey, profile } of cases) {
  const pair = facts.filter(f => f.key === sessionKey);
  const owner = profile === "gateway-owner";
  assert.deepEqual(pair.map(f => f.hook), ["before_prompt_build", "before_model_request"]);
  for (const f of pair) {
    assert.equal(f.channel, "webchat");
    assert.equal(f.trigger, "user");
    assert.ok(!f.job && f.run && f.run === pair[0].run);
    // The pinned built-in memory slot, unlike the native probe provider,
    // supplies no memoryAudience. It is never used to establish the sender.
    assert.equal(f.audience, process.env.TEST_MEMORY_HOST === '1' ? undefined : owner ? "owner-private" : "conversation");
    assert.equal(f.provenance, undefined);
  }
  const last = pair[1];
  assert.equal(last.source, "external_user");
  assert.equal(last.conflict, kind === "owner-cli");
  assert.equal(last.owner, owner);
  assert.ok(last.direct && last.sameRoute && !last.storeDisabled);
  assert.ok([last.profile, last.sender, last.requester].every(id => id === profile));
  console.log(kind, last.audience, last.source, "profile matched");
}
const scheduled = facts.filter(f => f.job);
assert.deepEqual(scheduled.map(f => f.hook), ["before_prompt_build", "before_model_request"]);
assert.ok(scheduled.every(f => f.trigger === "cron" && !f.audience && !f.owner));
assert.equal(scheduled[0].provenance, "internal_system");
assert.equal(scheduled[1].source, "internal_system");
console.log("cron: internal_system, no audience; mismatch stopped before execution");
