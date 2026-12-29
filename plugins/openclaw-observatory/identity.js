// Identity-only routing. Neither an account mapping nor a session key is a memory grant.
import { isDeepStrictEqual as equal } from "node:util";
import { parseAgentSessionKey } from "openclaw/plugin-sdk/routing";
import { exact } from "./reader.js";

const id = value => typeof value === "string" && /^[a-zA-Z0-9._:-]{1,80}$/.test(value);
const accountId = value => typeof value === "string" && value.length > 0 && value.length <= 200 &&
  value.trim() === value && !/[\p{C}\p{Zl}\p{Zp}]/u.test(value);

// Only the two host session families exercised by this adapter. Never use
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

function route(ctx) {
  if (!ctx || ctx.trigger !== "user" || ctx.jobId != null || ctx.turnTainted === true ||
      !id(ctx.agentId) || sessionAgent(ctx.sessionKey) !== ctx.agentId ||
      !accountId(ctx.sessionId) || !accountId(ctx.runId) ||
      (ctx.channelContext?.chat?.type != null && ctx.channelContext.chat.type !== "direct")) return;
  const { agentId, sessionKey, sessionId, runId, channel, messageProvider } = ctx;
  return { agentId, sessionKey, sessionId, runId, channel, messageProvider,
    sender: ctx.senderId, nested: ctx.channelContext?.sender?.id };
}

export function conversation(instance, event, ctx, buildOrigin) {
  if (!id(instance) || !route(ctx) || event?.requestKind !== "turn" || !Array.isArray(event.messages)) return;
  const source = event.messages.at(-1), p = source?.provenance, meta = source?.__openclaw;
  if (source?.role !== "user" || meta?.modelPromptProjection !== undefined || p?.jobId != null) return;
  const account = (kind, external_id) => ({ harness: "openclaw", instance, kind, external_id });
  const observer = account("agent", ctx.agentId);
  if (p?.kind === "inter_session") {
    const sender = peer(p, ctx.agentId);
    if (!sender || !peer(buildOrigin, ctx.agentId) || buildOrigin.sourceSessionKey !== p.sourceSessionKey ||
        (ctx.inputProvenance != null && (!peer(ctx.inputProvenance, ctx.agentId) ||
          ctx.inputProvenance.sourceSessionKey !== p.sourceSessionKey))) return;
    return { observer, sender: account("agent", sender) };
  }
  const external = origin => origin?.kind === "external_user" && origin.sourceSessionKey == null &&
    origin.sourceTool == null && origin.jobId == null;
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
export function identityHooks(instance, post, report, now = () => performance.now()) {
  const pending = new Map();
  function check(_event, ctx) {
    pending.delete(ctx?.runId);
    try {
      const binding = route(ctx);
      if (!binding || ctx.turnTainted !== false) return;
      ctx.hookInvocation.assertActive();
      const start = now();
      for (const [run, item] of pending) if (item.until <= start) pending.delete(run);
      if (pending.size >= 64) return;
      const p = ctx.inputProvenance;
      const origin = p == null ? undefined : { kind: p.kind, sourceTool: p.sourceTool,
        sourceSessionKey: p.sourceSessionKey, jobId: p.jobId };
      if (origin && origin.kind !== "external_user" && !peer(origin, ctx.agentId)) return;
      pending.set(ctx.runId, { binding, origin, until: start + 5000 });
    } catch { /* Missing host evidence is not an identity. */ }
  }
  async function attach(event, ctx) {
    const item = pending.get(ctx?.runId);
    if (!item || item.used) return;
    item.used = true;
    const { binding, origin, until } = item;
    const valid = () => pending.get(binding.runId) === item && now() < until && equal(route(ctx), binding);
    try {
      if (!valid()) return;
      const pair = conversation(instance, event, ctx, origin);
      if (!pair) return;
      const result = await post(pair);
      if (!valid() || !equal(pair, conversation(instance, event, ctx, origin)) ||
          !exact(result, ["scope", "expiresAt", "match"]) || !equal(result.scope, pair) ||
          !Number.isSafeInteger(result.expiresAt) || result.expiresAt <= Date.now() ||
          result.expiresAt > Date.now() + 1000) return;
      const m = result.match;
      if (m !== null && (!exact(m, ["space", "observer", "subject"]) || typeof m.space !== "string" ||
          !/^[0-9a-f]{32}$/.test(m.space) || !id(m.observer) || !id(m.subject) || m.observer === m.subject)) return;
      report(m);
    } catch { /* No fallback, no exceptions into model dispatch. */ }
    finally { if (pending.get(binding.runId) === item) pending.delete(binding.runId); }
  }
  return { check, attach };
}
