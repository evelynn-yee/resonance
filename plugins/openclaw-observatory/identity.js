// Shared routing for identity probes and unified recall. Neither an account mapping nor a session key is a memory grant.
import { isDeepStrictEqual as equal } from "node:util";
import { parseAgentSessionKey } from "openclaw/plugin-sdk/routing";
import { exact } from "./reader.js";

const id = value => typeof value === "string" && /^[a-zA-Z0-9._:-]{1,80}$/.test(value);
const accountId = value => typeof value === "string" && value.length > 0 && value.length <= 200 &&
  value.trim() === value && !/[\p{C}\p{Zl}\p{Zp}]/u.test(value);

// WebChat and sessions_send retain their original route allowlist. Never use
// resolveAgentIdFromSessionKey's fallback for missing or unscoped addresses.
function sessionAgent(key) {
  if (typeof key !== "string" || key.length > 160) return;
  const parsed = parseAgentSessionKey(key);
  if (!parsed || !/^[a-z0-9][a-z0-9_-]{0,63}$/.test(parsed.agentId) ||
      key !== `agent:${parsed.agentId}:${parsed.rest}` ||
      !/^(?:main|dashboard:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/.test(parsed.rest)) return;
  return parsed.agentId;
}

function peer(p, me) {
  if (p?.kind !== "inter_session" || p.sourceTool !== "sessions_send" || p.jobId != null) return;
  const agent = sessionAgent(p.sourceSessionKey);
  if (agent && agent !== me) return agent;
}

// Only use Discord observations emitted by the channel runtime. Discord DMs
// have a channel of their own: the native chat ID is NOT the user ID.
const snowflake = value => typeof value === "string" && /^[1-9][0-9]{16,19}$/.test(value) &&
  BigInt(value) < 2n ** 64n;

function discordRoute(ctx, policy) {
  const { agentId, sessionKey, senderId, chatId, channelId, accountId, channelContext } = ctx;
  if (!["direct", "direct-and-guild"].includes(policy) || ctx.messageProvider !== "discord" ||
      !/^[a-z0-9][a-z0-9_-]{0,63}$/.test(agentId) || !id(accountId) || !snowflake(senderId) ||
      !snowflake(chatId) || senderId === chatId || channelContext?.sender?.id !== senderId ||
      channelContext?.chat?.id !== chatId || channelContext.sender.isBot === true) return;
  const prefix = `agent:${agentId}:`;
  const group = sessionKey === `${prefix}discord:channel:${chatId}`;
  const type = group ? "channel" : "direct";
  if (channelContext.chat.type != null && channelContext.chat.type !== type) return;
  if (group) {
    if (policy !== "direct-and-guild" || channelId !== chatId) return;
  } else {
    const keys = ["main", `direct:${senderId}`, `discord:direct:${senderId}`, `discord:${accountId}:direct:${senderId}`];
    if (!keys.some(s => sessionKey === prefix + s) || (channelId !== senderId && channelId !== chatId)) return;
  }
  return { accountId, channelId, chatId, type };
}

const external = origin => origin?.kind === "external_user" && origin.sourceSessionKey == null &&
  origin.sourceTool == null && origin.jobId == null;

function discordSender(binding, meta, origins) {
  const { sender, sessionKey, discord: { accountId, chatId, type } } = binding;
  const identity = meta?.senderIdentity, origin = meta?.requesterOrigin;
  // Normal channel turns can omit input provenance. Require positive transport,
  // sender and requester facts instead; never infer a person from missing fields.
  if (origins.some(p => p != null && (!external(p) || (p.sourceChannel != null && p.sourceChannel !== "discord"))) ||
      identity?.type !== "observation" || identity.pluginId !== "discord" || identity.accountId !== accountId ||
      !["unknown", "human"].includes(identity.senderKind) || identity.id !== sender || meta.senderId !== sender ||
      meta.transport?.channel !== "discord" || !snowflake(meta.transport.messageId) ||
      origin?.messageProvider !== "discord" || origin.accountId !== accountId || origin.senderId !== sender ||
      origin.sessionKey !== sessionKey || origin.chatType !== type || origin.conversationId !== chatId ||
      (type === "channel" ? origin.groupId !== chatId || !snowflake(origin.groupSpace)
        : origin.groupId != null || origin.groupSpace != null)) return;
  return sender;
}

function route(ctx, policy) {
  if (!ctx || ctx.trigger !== "user" || ctx.jobId != null || ctx.turnTainted === true ||
      !id(ctx.agentId) || !accountId(ctx.sessionId) || !accountId(ctx.runId)) return;
  const { agentId, sessionKey, sessionId, runId, channel, messageProvider } = ctx;
  const discord = channel === "discord" ? discordRoute(ctx, policy) : undefined;
  if (channel === "discord" ? !discord : sessionAgent(sessionKey) !== agentId ||
      (ctx.channelContext?.chat?.type != null && ctx.channelContext.chat.type !== "direct")) return;
  return { agentId, sessionKey, sessionId, runId, channel, messageProvider, discord,
    sender: ctx.senderId, nested: ctx.channelContext?.sender?.id, bot: ctx.channelContext?.sender?.isBot === true };
}

export function conversation(instance, event, ctx, buildOrigin, policy = "off") {
  const binding = route(ctx, policy);
  if (!id(instance) || !binding || event?.requestKind !== "turn" || !Array.isArray(event.messages)) return;
  const source = event.messages.at(-1), p = source?.provenance, meta = source?.__openclaw;
  if (source?.role !== "user" || meta?.modelPromptProjection !== undefined || p?.jobId != null) return;
  const account = (kind, external_id) => ({ harness: "openclaw", instance, kind, external_id });
  const observer = account("agent", ctx.agentId);
  if (binding.discord) {
    const sender = discordSender(binding, meta, [buildOrigin, ctx.inputProvenance, p]);
    if (!sender) return;
    return { observer, sender: { harness: "discord", instance, kind: "human", external_id: sender } };
  }
  if (p?.kind === "inter_session") {
    const sender = peer(p, ctx.agentId);
    if (!sender || !peer(buildOrigin, ctx.agentId) || buildOrigin.sourceSessionKey !== p.sourceSessionKey ||
        (ctx.inputProvenance != null && (!peer(ctx.inputProvenance, ctx.agentId) ||
          ctx.inputProvenance.sourceSessionKey !== p.sourceSessionKey))) return;
    return { observer, sender: account("agent", sender) };
  }
  if (!external(p) || (buildOrigin != null && !external(buildOrigin)) ||
      (ctx.inputProvenance != null && !external(ctx.inputProvenance)) ||
      ctx.channel !== "webchat" || ctx.messageProvider !== "webchat") return;
  const origin = meta?.requesterOrigin, profile = meta?.senderIdentity;
  if (profile?.type !== "profile" || !accountId(profile.id) || meta.senderId !== profile.id ||
      origin?.operatorProfileId !== profile.id || origin.chatType !== "direct" ||
      origin.messageProvider !== "webchat" || origin.sessionKey !== ctx.sessionKey ||
      [ctx.senderId, ctx.channelContext?.sender?.id].some(v => v != null && v !== profile.id)) return;
  return { observer, sender: account("human", profile.id) };
}

// One matching build per lookup. No transcript, prompt, session key, run ID or
// channel metadata goes to Observatory. The result is not a hook return value.
export function identityHooks(instance, post, report, options) {
  return boundHooks(instance, {
    current: () => true,
    lookup: pair => post(pair),
    finish(result) {
      if (!exact(result, ["scope", "expiresAt", "match"])) return;
      const m = result.match;
      if (m !== null && (!exact(m, ["space", "observer", "subject"]) || typeof m.space !== "string" ||
          !/^[0-9a-f]{32}$/.test(m.space) || !id(m.observer) || !id(m.subject) || m.observer === m.subject)) return;
      report(m);
    },
  }, options);
}

// A preflight is single-use for identity probes. Unified dispatch locks the turn
// for retries, tool continuations and agent_end, renewing the same window on
// each validated dispatch. Invalidation uses that window too.
const preflightMs = 5000;
const turnWindowMs = 300000;

export function boundHooks(instance, handler, { now = () => performance.now(), discord = "off" } = {}) {
  const pending = new Map();
  // Rebuilt prompts must not turn a rejected attempt into a fresh grant.
  // Bound the invalidation cache; on overflow suspend all grants for one TTL.
  const denied = new Map();
  let suspendUntil = -1;
  function deny(run) {
    if (!handler.observe || !run) return;
    const start = now();
    for (const [key, until] of denied) if (until <= start) denied.delete(key);
    if (denied.size >= 256) suspendUntil = start + turnWindowMs;
    else denied.set(run, start + turnWindowMs);
  }
  function check(event, ctx) {
    const previous = pending.get(ctx?.runId);
    pending.delete(ctx?.runId);
    try {
      const binding = route(ctx, discord);
      if (!binding || ctx.turnTainted !== false) return;
      ctx.hookInvocation.assertActive();
      const start = now();
      for (const [run, item] of pending) if (item.until <= start) pending.delete(run);
      if (pending.size >= 64) return;
      const p = ctx.inputProvenance;
      const origin = p == null ? undefined : { kind: p.kind, sourceTool: p.sourceTool,
        sourceSessionKey: p.sourceSessionKey, sourceChannel: p.sourceChannel, jobId: p.jobId };
      if (origin && origin.kind !== "external_user" && !peer(origin, ctx.agentId)) return;
      const original = handler.original?.(event, ctx);
      // A repeated build of this run is not a new chance to bind a message.
      if (previous?.lock && previous.until > start) {
        if (previous.used || !equal(binding, previous.binding) || !equal(origin, previous.origin) ||
            !equal(original, previous.original)) return;
        pending.set(ctx.runId, previous);
      } else pending.set(ctx.runId, { binding, origin, original, until: start + preflightMs });
    } catch { /* Missing host evidence is not an identity. */ }
    finally {
      if (!pending.has(ctx?.runId) || previous?.used || (previous?.lock && previous !== pending.get(ctx?.runId))) deny(ctx?.runId);
    }
  }
  // This notification is not a grant. A missing or late notification can
  // only prevent enrichment; it cannot replace the route or the preflight.
  function boundary(event, ctx) {
    const item = pending.get(ctx?.runId);
    if (!item?.original) return;
    try {
      const p = ctx.inputProvenance;
      if (!item.used && now() < item.until && equal(route(ctx, discord), item.binding) &&
          (p == null || (external(p) && (p.sourceChannel == null || p.sourceChannel === ctx.channel))) &&
          event.runId === ctx.runId && event.sessionId === ctx.sessionId) {
        const proof = handler.boundary(event);
        if (proof && (!item.boundary || equal(proof, item.boundary))) {
          item.boundary = proof;
          return;
        }
      }
    } catch { /* Invalid notification. */ }
    deny(ctx.runId);
    pending.delete(ctx.runId);
  }
  async function attach(event, ctx) {
    const item = pending.get(ctx?.runId);
    if (!item || item.used) { deny(ctx?.runId); return; }
    item.used = true;
    const { binding, origin, until } = item;
    const valid = () => pending.get(binding.runId) === item && now() < until && equal(route(ctx, discord), binding);
    const inspect = () => {
      const frame = handler.frame ? handler.frame(event, Boolean(item.lock)) : event;
      if (!frame) return;
      const pair = conversation(instance, frame, ctx, origin, discord);
      if (!pair) return;
      const messageId = binding.discord && frame.messages.at(-1).__openclaw.transport.messageId;
      const input = handler.current(frame, ctx, origin, pair, {
        previous: item.captureProof, proof: item.original, receipt: item.boundary,
      });
      if (input) return { pair, messageId, input };
    };
    try {
      if (!valid()) return;
      const inspected = inspect();
      if (!inspected) return;
      const { pair, input } = inspected;
      const lock = handler.lock?.(inspected);
      if (item.lock && !equal(item.lock, lock)) return;
      let result;
      try { result = await handler.lookup(pair, input); } catch { /* A read failure is not a change of sender. */ }
      if (!valid() || !equal(inspected, inspect())) return;
      let finished;
      if (equal(result?.scope, pair) && Number.isSafeInteger(result.expiresAt) &&
          result.expiresAt > Date.now() && result.expiresAt <= Date.now() + 1000) {
        finished = handler.finish(result, event, input);
      }
      if (lock) {
        // Even a card miss can be followed by a fresh read. Only the FIRST
        // dispatch can grant capture; a failed or unbound retry revokes it.
        if (!item.lock) item.captureBinding = finished?.captureBinding;
        else if (item.captureBinding !== finished?.captureBinding) {
          if (item.captureBinding && finished?.captureBinding) finished = undefined; // Changed link or notebook.
          item.captureBinding = undefined;
        }
        item.lock = lock;
        item.captureProof = input.captureProof;
        item.until = now() + turnWindowMs;
        item.used = false;
      }
      return finished?.projection;
    } catch { /* No fallback, no exceptions into model dispatch. */ }
    finally {
      if (item.used && pending.get(binding.runId) === item) {
        deny(binding.runId);
        pending.delete(binding.runId);
      }
    }
  }
  async function end(event, ctx) {
    const blocked = denied.delete(ctx?.runId) || now() < suspendUntil;
    const item = pending.get(ctx?.runId);
    if (!item) return;
    pending.delete(ctx.runId);
    try {
      if (blocked || !handler.observe || item.used || !item.captureBinding || !item.lock?.observation || event?.success !== true || event.error != null ||
          event.aborted === true || (ctx.completedTurn && ctx.completedTurn.sessionId !== item.binding.sessionId) ||
          now() >= item.until || !equal(route(ctx, discord), item.binding) || !Array.isArray(event.messages)) return;
      if (ctx.memoryAudience) ctx.assertMemoryAudienceCurrent();
      // Never search prior turns for a match. Re-authorize only the latest
      // user, matching the source actually validated at model dispatch.
      const index = event.messages.findLastIndex(m => m.role === "user");
      let source = event.messages[index];
      const replay = source?.__openclaw?.modelPromptProjection;
      if (item.lock.enriched && !handler.matchesReplay(source, replay, item.lock)) return;
      if (replay !== undefined) {
        const raw = source.content;
        const clean = typeof raw === 'string' ? raw : Array.isArray(raw) && raw.length === 1 &&
          raw[0]?.type === 'text' ? raw[0].text : undefined;
        if (ctx.channel !== 'webchat' || !clean || (!item.lock.enriched && !equal(replay, { version: 1, text: clean }))) return;
        const { modelPromptProjection, ...meta } = source.__openclaw;
        source = { ...source, __openclaw: meta }; // Only after exact projection equality; digest checked below.
      }
      const pair = conversation(instance, { requestKind: "turn", messages: [source] }, ctx, item.origin, discord);
      if (!equal(pair, item.lock.pair)) return;
      await handler.observe(source, ctx, item.lock, item.origin, item.captureBinding,
        { event, index, replay, proof: item.captureProof });
    } catch { /* No retry, logging of user material or effect on delivery. */ }
  }
  return handler.lock ? { check, attach, end, boundary } : { check, attach };
}
