// Opt-in scratch probe only. Real app-server + installed relay transform, wired
// manually. No Gateway, upstream provider, real user data or production hooks.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { join, resolve } from "node:path";
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";

const { HOME, OPENCLAW_ROOT: root } = process.env;
assert.equal(resolve("."), HOME);
assert.equal(process.env.OPENCLAW_STATE_DIR, join(HOME, "state"));
assert.ok(process.env.REHEARSAL_CARDS);
assert.equal(resolve(process.env.REHEARSAL_CARDS), join(HOME, "cards.json"));
const dist = join(root, "dist");
async function internal(prefix, name) {
  const files = readdirSync(dist).filter(f => f.startsWith(prefix + "-") && f.endsWith(".mjs"));
  assert.equal(files.length, 1);
  const mod = await import(join(dist, files[0]));
  const fn = Object.values(mod).find(f => f.name === name);
  assert.ok(fn, name);
  return fn;
}
const makeRelay = await internal("inference-context", "createCodexInferenceContext");
const readMetadata = await internal("inference-metadata", "readCodexInferenceMetadata");
const relay = makeRelay(() => {});
const card = "Cobalt-Pinwheel-401";
const correction = "Topaz-Kite-502";
const visible = "Visible-Lantern-138";
const answer = "Folded-Bird-655";
let marker = card;
let observedTaint;
// The probe is not the connector: force a marker even without authorization
// to test placement. The actual plugin must not release data on "unknown".
initializeGlobalHookRunner({ plugins: [{ id: "probe" }], hooks: [], typedHooks: [
  { pluginId: "probe", hookName: "before_prompt_build", handler: (_, ctx) => {
    observedTaint = ctx.turnTainted;
    return marker ? { appendSystemContext: "Fictional data only: " + marker } : undefined;
  } },
  { pluginId: "probe", hookName: "before_model_request", handler: () => { throw Error("unexpected embedded dispatch"); } },
] });
const prepare = () => build({ ctx: { agentId: "rook", trigger: "user", runId: "mock" },
  prompt: visible, developerInstructions: "Fictional exercise.", messages: [] });
const captured = [];
const mock = createServer(async (req, res) => {
  if (req.method !== "POST" || req.url !== "/v1/responses") {
    res.writeHead(404).end();
    return;
  }
  const parts = [];
  for await (const part of req) parts.push(part);
  const body = JSON.parse(Buffer.concat(parts));
  const meta = readMetadata(body, req.headers);
  assert.equal(meta.requestKind, "turn");
  // No relay in the fallback control.
  const prepared = meta.generation ? relay.prepare(body, meta) : { body, assertCurrent() {} };
  prepared.assertCurrent();
  prepared.retain?.(Buffer.byteLength(JSON.stringify(prepared.body)));
  captured.push({ body, meta, outbound: prepared.body });
  const id = "resp_" + captured.length;
  const item = { type: "message", id: "msg_" + captured.length, role: "assistant",
    status: "completed", content: [{ type: "output_text", text: answer, annotations: [] }] };
  res.writeHead(200, { "Content-Type": "text/event-stream" });
  for (const event of [
    { type: "response.created", response: { id, status: "in_progress", output: [] } },
    { type: "response.output_item.done", output_index: 0, item },
    { type: "response.completed", response: { id, status: "completed", output: [item] } },
  ]) res.write("event: " + event.type + "\ndata: " + JSON.stringify(event) + "\n\n");
  res.end();
});
mock.listen(0, "127.0.0.1");
await once(mock, "listening");
const codexHome = join(HOME, "codex");
mkdirSync(codexHome);
writeFileSync(join(codexHome, "config.toml"), `
model = "fixture"
model_provider = "fixture"
check_for_update_on_startup = false
[analytics]
enabled = false
[feedback]
enabled = false
[model_providers.fixture]
name = "Fixture"
base_url = "http://127.0.0.1:${mock.address().port}/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
`);
async function launch() {
  const block = "http://127.0.0.1:1";
  const child = spawn(join(root, "extensions/codex/node_modules/.bin/codex"), ["app-server"], {
    env: { HOME, CODEX_HOME: codexHome, PATH: process.env.PATH, NO_PROXY: "127.0.0.1",
      HTTP_PROXY: block, HTTPS_PROXY: block, ALL_PROXY: block },
  });
  child.stderr.pipe(process.stderr, { end: false });
  const exit = once(child, "exit");
  stop = () => child.kill();
  const events = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  let id = 0;
  function send(msg) { child.stdin.write(JSON.stringify(msg) + "\n"); }
  async function receive(match) {
    for (;;) {
      const { done, value } = await events.next();
      assert.ok(!done, "app-server stopped");
      const msg = JSON.parse(value);
      if (msg.error) throw Error(JSON.stringify(msg.error));
      if (msg.method === "error") throw Error(JSON.stringify(msg.params));
      if (match(msg)) return msg;
    }
  }
  async function rpc(method, params) {
    send({ id: ++id, method, params });
    return (await receive(m => m.id === id)).result;
  }
  const info = await rpc("initialize", { clientInfo: { name: "fixture", version: "1" },
    capabilities: { experimentalApi: true } });
  assert.match(info.userAgent, /0\.178\.0\b/);
  send({ method: "initialized" });
  return { rpc, receive, close: async () => {
    child.stdin.end();
    await exit;
    stop = undefined;
  } };
}
let client, stop;
const options = { model: "fixture", modelProvider: "fixture", approvalPolicy: "never",
  sandbox: "read-only", cwd: HOME };
const has = (x, key) => JSON.stringify(x).includes(key);
async function run(threadId, built) {
  const lease = built.fallback ? null : await relay.register({ threadId, signal: new AbortController().signal,
    text: built.turnDeveloperInstructions ?? "", assertCurrent() {} });
  await client.rpc("turn/start", { threadId, input: [{ type: "text", text: built.prompt }],
    ...(lease ? { responsesapiClientMetadata: { openclaw_inference_generation: lease.generation } } : {}) });
  const end = await client.receive(m => m.method === "turn/completed");
  assert.equal(end.params.turn.status, "completed");
  lease?.release();
  const { thread } = await client.rpc("thread/read", { threadId, includeTurns: true });
  assert.ok(has(thread, visible) && has(thread, answer));
  return thread;
}
try {
  const first = await prepare();
  assert.equal(observedTaint, "unknown");
  assert.equal(first.prompt, visible);
  assert.ok(!has(first.threadDeveloperInstructions, card));
  assert.ok(has(first.turnDeveloperInstructions, card));
  client = await launch();
  const { thread } = await client.rpc("thread/start", { ...options,
    developerInstructions: first.threadDeveloperInstructions });
  const clean = obj => assert.ok(!has(obj, card) && !has(obj, correction));
  const saved = new Set();
  let reply;
  for (const [i, current] of [card, correction, null, null].entries()) {
    marker = current;
    if (i === 3) {
      await client.close();
      client = await launch();
      const resumed = await client.rpc("thread/resume", { ...options, threadId: thread.id,
        developerInstructions: first.threadDeveloperInstructions });
      clean(resumed.thread);
      assert.equal(resumed.thread.turns.length, i);
    }
    const state = await run(thread.id, i ? await prepare() : first);
    assert.ok(state.path.startsWith(codexHome + "/"));
    saved.add(state.path);
    if (!i) {
      reply = state.turns[0].items.find(item => item.type === "agentMessage")?.text;
      assert.equal(reply, answer);
    }
    assert.equal(state.turns.length, i + 1);
    clean(state);
    assert.equal(captured.length, i + 1);
    const { body, outbound, meta } = captured[i];
    clean(body);
    clean({ ...outbound, instructions: undefined });
    for (const value of [card, correction]) {
      assert.equal((outbound.instructions ?? "").split(value).length - 1, Number(value === current));
    }
    assert.throws(() => relay.prepare(body, meta), /no current admitted parent/);
    if (!i) {
      clean(relay.prepare(body, { ...meta, requestKind: "compaction" }).body);
      clean(relay.prepare(body, { ...meta, parentThreadId: "other" }).body);
      const fork = await relay.fork({ sourceThreadId: thread.id, threadId: "side",
        signal: new AbortController().signal, assertCurrent() {} });
      const question = relay.prepare(body, { ...meta, threadId: "side", generation: fork.generation });
      assert.ok(has(question.body.instructions, card));
      fork.release();
      console.log("Prepared side-fork reused prior context; compaction and ordinary child did not.");
    }
  }
  console.log("Warm correction, withdrawal and cold resume passed.");
  const fallback = await client.rpc("thread/start", { ...options, developerInstructions: first.developerInstructions });
  const stored = await run(fallback.thread.id, { prompt: visible, fallback: true });
  assert.ok(!has(stored, card) && has(captured.at(-1).body, card));
  assert.ok(stored.path.startsWith(codexHome + "/"));
  await client.close();
  for (const path of saved) {
    const data = readFileSync(path, "utf8");
    assert.ok(data.includes(visible) && data.includes(answer));
    clean(data);
  }
  const rows = readFileSync(stored.path, "utf8").trim().split("\n").map(JSON.parse);
  assert.ok(rows.some(row => row.payload.role === "developer" && has(row, card)));
  console.log("Relay rollout clean; fallback developer item persisted despite clean thread/read.");
  // Hand off a simulated recorder envelope, never the relay request itself.
  writeFileSync("native.json", JSON.stringify({ prompt: first.prompt, reply, card, correction }));
} finally {
  stop?.();
  relay.close();
  resetGlobalHookRunner();
  mock.close();
}
