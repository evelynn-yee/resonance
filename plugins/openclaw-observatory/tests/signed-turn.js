// Separate experiment, NOT a fallback for reader.js. One signed first turn,
// one pinned model and one ephemeral owner key for the lifetime of this host.
import { verify } from "node:crypto";
import { rehearsal as route } from "../fixture.js";
import { render } from "../reader.js";

const text = "Paper-heron?";
const messageId = "one";
const signed = Buffer.from(JSON.stringify({ accountId: route.accountId, sender: route.senderId,
  room: route.chatId, messageId, text }));
const scope = Object.freeze({ ...route, purpose: "synthetic_request_v1" });
const exact = (obj, keys) => !!obj && Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k));

function bound(ctx, publicKey) {
  const { sender, chat } = ctx.channelContext;
  if (ctx.trigger !== "user" || ctx.jobId != null || ctx.readOnly || ctx.turnTainted === true ||
      (ctx.inputProvenance !== undefined && ctx.inputProvenance?.kind !== "external_user") ||
      ctx.memoryAudience?.kind !== "owner-private" || ctx.memoryAudience.agentId !== route.agentId ||
      !Object.entries(route).every(([k, v]) => ctx[k] === v) || chat.type !== "direct" ||
      chat.id !== route.chatId || sender.id !== route.senderId || sender.paperId !== messageId ||
      !verify(null, signed, publicKey, Buffer.from(sender.paperSignature, "base64"))) return false;
  ctx.assertMemoryAudienceCurrent();
  return true;
}

// Runs before the reader, only on the fixture endpoint. Never turn a conflicting
// storage instruction into a successful authorization.
export function noStore(event) {
  if (event.runtime === "embedded" && event.requestKind === "turn" &&
      event.provider === route.modelProviderId && event.model === route.modelId &&
      event.payload?.model === route.modelId && !Object.hasOwn(event.payload, "store")) {
    return { payload: { ...event.payload, store: false } };
  }
}

function select(event) {
  const body = event.payload;
  if (event.runtime !== "embedded" || event.requestKind !== "turn" || event.contextSpans?.length ||
      event.provider !== route.modelProviderId || event.model !== route.modelId ||
      !exact(body, ["model", "messages", "stream", "stream_options", "max_completion_tokens", "store"]) ||
      body.model !== route.modelId || body.store !== false || body.stream !== true ||
      !exact(body.stream_options, ["include_usage"]) || body.stream_options.include_usage !== true ||
      body.max_completion_tokens !== 1024 || !Array.isArray(body.messages) || body.messages.length !== 3 ||
      !body.messages.every((m, i) => exact(m, ["role", "content"]) && typeof m.content === "string" &&
        m.role === (i === 0 ? "system" : "user") && !m.content.includes("Observatory ·")) ||
      !Array.isArray(event.messages) || event.messages.length !== 2) return;
  const last = body.messages.at(-1), source = event.messages.at(-1);
  const meta = source.__openclaw, origin = meta?.requesterOrigin;
  if (source.role !== "user" || source.content !== last.content || source.provenance?.kind !== "external_user" ||
      meta?.senderIsOwner !== true || meta.senderId !== route.senderId || meta.modelPromptProjection !== undefined ||
      meta.transport?.messageId !== messageId || meta.transport.channel !== route.channel ||
      origin?.sessionKey !== route.sessionKey || origin.accountId !== route.accountId ||
      origin.messageProvider !== route.channel || origin.chatType !== "direct" ||
      origin.conversationId !== route.chatId || origin.senderId !== route.senderId) return;
  // No arbitrary prefix, merged text, quoting, steering or history. The text
  // check establishes equality only; all trust comes from metadata and signature.
  const stamp = /^\[[A-Za-z]{3} \d{4}-\d\d-\d\d \d\d:\d\d UTC\] /.exec(last.content);
  const header = 'Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"kit"}}\n```\n\n';
  if (stamp && last.content === stamp[0] + header + text) return last;
}

export function signedTurn(publicKey, read) {
  let ticket, consumed = false;
  return {
    check(event, ctx) {
      ticket = undefined;
      if (consumed || !ctx.runId || ctx.turnTainted !== false || event.prompt !== text ||
          event.messages.length !== 0 || !bound(ctx, publicKey)) return;
      ctx.hookInvocation.assertActive();
      ticket = { run: ctx.runId, until: performance.now() + 5000 };
    },
    async attach(event, ctx) {
      const current = ticket;
      ticket = undefined;
      if (!current || consumed || ctx.runId !== current.run) return;
      consumed = true;
      const last = select(event);
      if (!last || !bound(ctx, publicKey) || performance.now() >= current.until) return;
      const input = last.content;
      const reply = await read(scope);
      const block = render(reply, scope);
      if (!block || select(event)?.content !== input || ctx.runId !== current.run ||
          !bound(ctx, publicKey) || performance.now() >= current.until || reply.expiresAt <= Date.now()) return;
      const messages = event.payload.messages.slice();
      messages[messages.length - 1] = { ...last, content: block + "\n\n" + input };
      return { payload: { ...event.payload, messages } };
    },
  };
}
