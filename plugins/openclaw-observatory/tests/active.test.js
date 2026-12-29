import test from "node:test";
import assert from "node:assert/strict";
import { activeHooks, choose } from "../active.js";
import { request, turn } from "./support.js";

const directory = [
  { id: "rook", label: "Rook", aliases: ["Shared"] },
  { id: "kit", label: "Kit", aliases: ["Star Bird", "K."] },
  { id: "fern", label: "Bird", aliases: ["Star Bird", "Shared", "F+", "Férn"] },
  { id: "ivy", label: "Ivy", aliases: ["Moss", "Ivy Lane"] },
  { id: "lane", label: "Lane", aliases: [] },
];
const pick = (...texts) => choose(directory, "rook", "kit", texts);

test("whole names, literal punctuation, Unicode, longest phrase, self, ambiguity and cap", () => {
  assert.deepEqual(pick("ＲＯＯＫ, KIT, K., Star Bird, Shared, Birdhouse, _Ivy"), ["kit"]);
  assert.deepEqual(pick("ＦＥ\u0301ＲＮ's note to Ivy Lane"), ["kit", "fern", "ivy"]);
  assert.deepEqual(pick("Ivy Lane, Moss, Ivy"), ["kit", "ivy"]);
  assert.deepEqual(pick("F+", "Lane, Moss"), ["kit", "fern", "lane"]);
  assert.deepEqual(pick("No mention.", "Bird, Bird, Ivy, Lane"), ["kit", "fern", "ivy"]);
  assert.deepEqual(pick("Observatory · Ivy"), ["kit"]);
  assert.equal(choose(directory, "rook", "unlisted", []), undefined);
  assert.equal(choose([...directory, directory[0]], "rook", "kit", []), undefined);
});

function reply(scope) {
  const common = { scope: structuredClone(scope), expiresAt: Date.now() + 950 };
  if (!scope.subjects) return { ...common, directory, observer: "rook", partner: "kit", revision: "a".repeat(64) };
  return { ...common, cards: scope.subjects.map(id => ({ id, fields: { person: "Card for " + id } })) };
}

test("only route, revision and chosen IDs cross socket; no source text or repeated reads", async () => {
  const calls = [];
  const hooks = activeHooks(async scope => { calls.push(scope); return reply(scope); });
  const event = request("Secret phrase: Moss, Ivy, Moss");
  hooks.check({}, turn());
  const out = await hooks.attach(event, turn());
  assert.equal(calls.length, 2);
  assert.doesNotMatch(JSON.stringify(calls), /Secret|Moss|Ivy/);
  assert.deepEqual(calls[1].subjects, ["kit", "ivy"]);
  assert.equal(out.payload.messages.at(-1).content.split("Card for ivy").length, 2);
  assert.equal(hooks.attach(event, turn()), undefined);
  assert.equal(calls.length, 2);
});

test("missing proof or mismatched contact never starts lookup", async () => {
  let calls = 0;
  const hooks = activeHooks(async () => { calls++; });
  for (const change of [{ senderId: "ivy" }, { sessionId: "new" }, { agentId: "owl" },
    { inputProvenance: undefined }, { memoryAudience: undefined }, { trigger: "cron" }]) {
    hooks.check({}, { ...turn(), ...change });
    assert.equal(await hooks.attach(request("Kit"), turn()), undefined);
  }
  assert.equal(calls, 0);
});

test("revalidate between reads and reject invalidated, expired, foreign or overbroad replies", async () => {
  for (const bad of ["revoked", "expired", "other", "swapped", "soul", "history", "denied", "oversize"]) {
    let calls = 0;
    const ctx = turn(), event = request("Ivy");
    for (const list of [event.messages, event.payload.messages]) list.splice(-1, 0, { role: "assistant", content: "Bird" });
    const hooks = activeHooks(async scope => {
      calls++;
      const data = reply(scope);
      if (bad === "revoked") ctx.assertMemoryAudienceCurrent = () => { throw Error(); };
      if (!scope.subjects) return data;
      if (bad === "expired") data.expiresAt = 1;
      if (bad === "other") data.scope.agentId = "owl";
      if (bad === "swapped") data.cards.reverse();
      if (bad === "soul") data.cards[0].fields.soul = "Excluded";
      if (bad === "history") event.messages.at(-2).content = "Changed";
      if (bad === "denied") return undefined;
      if (bad === "oversize") data.cards[0].fields.person = "x".repeat(401);
      return data;
    });
    hooks.check({}, ctx);
    assert.equal(await hooks.attach(event, ctx), undefined, bad);
    assert.equal(calls, bad === "revoked" ? 1 : 2);
  }
});

test("use matching visible assistant text blocks, not tool or reasoning blocks", async () => {
  for (const type of ["text", "thinking", "toolCall"]) {
    const event = request("Next");
    event.messages.unshift({ role: "assistant", content: [{ type, text: "Ivy" }] });
    event.payload.messages.splice(-1, 0, { role: "assistant", content: "Ivy" });
    const hooks = activeHooks(async scope => reply(scope));
    hooks.check({}, turn());
    const out = await hooks.attach(event, turn());
    assert.equal(out.payload.messages.at(-1).content.includes("Card for ivy"), type === "text");
  }
});
