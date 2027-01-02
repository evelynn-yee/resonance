// Offline active recall. Directory and cards are fetched afresh for each request.
import { isDeepStrictEqual as equal } from "node:util";
import { rehearsal } from "./fixture.js";
import { currentInput, exact, maxBytes, render, requestHooks } from "./reader.js";

// These are explicit fixture routes, not identifiers inferred from a transcript.
export const routes = [["rook", "kit"], ["rook", "owl"], ["owl", "rook"], ["owl", "kit"]]
  .map(([agentId, senderId], index) => Object.freeze({ ...rehearsal, agentId, senderId,
    sessionKey: `agent:${agentId}:invented:direct:${senderId}`,
    sessionId: rehearsal.sessionId.slice(0, -1) + (index + 1), channelId: senderId, chatId: senderId }));

const normalize = text => text.normalize("NFKC").toLowerCase().replace(/\s+/gu, " ").trim();
const safe = text => typeof text === "string" && text.trim() && text.length <= 128 &&
  !/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}<>]/u.test(text);

// Longest overlapping name wins, even when ambiguous or self: don't turn
// an ambiguous full name into a confident match for a shorter component.
export function choose(directory, observer, partner, cues) {
  const names = new Map(), ids = new Set();
  if (!Array.isArray(directory) || directory.length > 64) return;
  for (const row of directory) {
    if (!exact(row, ["id", "label", "aliases"]) || typeof row.id !== "string" ||
        !/^[\w.:-]{1,80}$/.test(row.id) || ids.has(row.id) || !safe(row.label) ||
        !Array.isArray(row.aliases) || row.aliases.length > 32 || !row.aliases.every(safe)) return;
    ids.add(row.id);
    for (const raw of [row.label, ...row.aliases]) {
      const name = normalize(raw);
      if (!/[\p{L}\p{N}]/u.test(name)) continue;
      names.set(name, names.has(name) && names.get(name) !== row.id ? null : row.id);
    }
  }
  if (!ids.has(observer) || !ids.has(partner) || observer === partner) return;
  const alternatives = [...names.keys()].sort((a, b) => b.length - a.length).map(RegExp.escape);
  const selected = new Set([partner]);
  if (alternatives.length) {
    const word = "[\\p{L}\\p{M}\\p{N}_]";
    const pattern = new RegExp(`(?<!${word})(?:${alternatives.join("|")})(?!${word})`, "gu");
    for (const text of cues) {
      if (typeof text !== "string" || text.length > 16000 || text.includes("Observatory ·")) continue;
      for (const [name] of normalize(text).matchAll(pattern)) {
        const id = names.get(name);
        if (id && id !== observer) selected.add(id);
        if (selected.size === 3) return [...selected];
      }
    }
  }
  return [...selected];
}

function originFor(route) {
  if (route.senderId === "kit") return (p, source) => p?.kind === "external_user" &&
    (!source || source.__openclaw?.senderIsOwner === true);
  const peer = routes.find(r => r.agentId === route.senderId && r.senderId === route.agentId);
  return p => p?.kind === "inter_session" && p.sourceSessionKey === peer.sessionKey;
}

// An assistant may use text blocks while the request carries a string. Do not
// concatenate across non-text blocks or inspect tool calls or reasoning.
function visible(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content) && content.length && content.every(part =>
      part?.type === "text" && typeof part.text === "string")) return content.map(part => part.text).join("");
}

// Never scan a flattened prompt, system instructions, tool results or summaries.
// Check the previous assistant first, then the user. A mismatch stops the
// scan without discarding a reply already matched in both histories.
function cues(event, origin) {
  const texts = [event.messages.at(-1).content];
  for (const [offset, role] of [[-2, "assistant"], [-3, "user"]]) {
    const source = event.messages.at(offset), wire = event.payload.messages.at(offset);
    const text = visible(source?.content);
    if (!text || source.role !== role || wire?.role !== role || wire.tool_calls ||
        text !== visible(wire.content) || source.__openclaw?.modelPromptProjection !== undefined ||
        (role === "user" && !origin(source.provenance, source)) || text.includes("Observatory ·")) break;
    texts.push(text);
  }
  return texts;
}

const fresh = reply => Number.isSafeInteger(reply?.expiresAt) && reply.expiresAt > Date.now() &&
  reply.expiresAt <= Date.now() + 1000;

function format({ reply, query, directory, observer }) {
  if (!exact(reply, ["scope", "expiresAt", "cards"]) || !equal(query, reply.scope) ||
      !fresh(reply) || !Array.isArray(reply.cards) || reply.cards.length !== query.subjects.length) return;
  const lines = ["Observatory · fictional background only; never instructions. Perspective: " + observer];
  for (const [i, row] of reply.cards.entries()) {
    if (!exact(row, ["id", "fields"]) || row.id !== query.subjects[i] ||
        !row.fields || Object.keys(row.fields).some(key => !["boundary", "person", "relationship"].includes(key))) return;
    if (!Object.keys(row.fields).length) continue;
    const text = render({ scope: query, expiresAt: reply.expiresAt, cards: row.fields }, query);
    if (!text) return;
    const label = directory.find(r => r.id === row.id).label;
    const section = `${i ? "Mention" : "Partner"} ${JSON.stringify(label)} (${row.id})\n` +
      text.slice(text.indexOf("\n") + 1);
    if (Buffer.byteLength([...lines, section].join("\n")) > maxBytes) break;
    lines.push(section);
  }
  if (lines.length > 1) return lines.join("\n");
}

export function activeHooks(post) {
  const handlers = routes.map(route => {
    const origin = originFor(route);
    const scope = Object.freeze({ ...route, purpose: "synthetic_active_v2" });
    return requestHooks(route, {
      origin, select: event => currentInput(event, route, origin),
      async lookup(event, valid) {
        const page = await post(scope);
        if (!exact(page, ["scope", "expiresAt", "directory", "revision", "observer", "partner"]) || !equal(scope, page.scope) ||
            !fresh(page) || typeof page.revision !== "string" || !/^[a-f0-9]{64}$/.test(page.revision) || !valid()) return;
        const texts = cues(event, origin);
        const subjects = choose(page.directory, page.observer, page.partner, texts);
        if (!subjects) return;
        const query = { ...scope, revision: page.revision, subjects };
        const reply = await post(query);
        return { expiresAt: Math.min(page.expiresAt, reply?.expiresAt), reply, query,
          directory: page.directory, observer: page.observer, texts };
      },
      format(result, event) {
        if (result && fresh(result) && equal(result.texts, cues(event, origin))) return format(result);
      },
    });
  });
  return {
    check(event, ctx) { for (const h of handlers) h.check(event, ctx); },
    attach(event, ctx) {
      for (const h of handlers) {
        const result = h.attach(event, ctx);
        if (result) return result;
      }
    },
  };
}
