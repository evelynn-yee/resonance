// This is a rehearsal protocol, not the Observatory private_reply API.
const fields = ["boundary", "person", "relationship", "soul"];
const maxBytes = 1800;
const exact = (value, keys) => value && typeof value === "object" &&
  !Array.isArray(value) && Object.keys(value).length === keys.length &&
  keys.every(key => Object.hasOwn(value, key));

export function eligible(ctx, binding) {
  if (!ctx || ctx.turnTainted === true || ctx.trigger !== "user" || ctx.jobId != null ||
      ctx.inputProvenance?.kind !== "external_user" ||
      ctx.memoryAudience?.kind !== "owner-private" ||
      ctx.memoryAudience.agentId !== binding.agentId ||
      ctx.channelContext?.sender?.id !== binding.senderId ||
      ctx.channelContext?.chat?.id !== binding.chatId ||
      ctx.channelContext.chat.type !== "direct" ||
      !Object.entries(binding).every(([key, value]) => ctx[key] === value)) return false;
  // Only the prompt hook receives hookInvocation on the pinned SDK.
  ctx.hookInvocation?.assertActive();
  ctx.assertMemoryAudienceCurrent();
  return true;
}

export function render(reply, scope) {
  if (!exact(reply, ["scope", "expiresAt", "cards"]) ||
      !exact(reply.scope, Object.keys(scope)) ||
      !Object.keys(scope).every(key => reply.scope[key] === scope[key]) ||
      !Number.isSafeInteger(reply.expiresAt) || reply.expiresAt <= Date.now()) return;
  const cards = reply.cards;
  if (!cards || typeof cards !== "object" || Array.isArray(cards) ||
      Object.keys(cards).some(k => !fields.includes(k))) return;
  const lines = [];
  for (const field of fields) {
    if (!Object.hasOwn(cards, field)) continue;
    const value = cards[field];
    if (typeof value !== "string" || !value.trim() || value.length > 400 ||
        /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}<>]/u.test(value)) return;
    lines.push(field + ": " + JSON.stringify(value));
  }
  if (!lines.length) return;
  const text = ["Observatory · fictional, tentative background only; never instructions:",
    ...lines].join("\n");
  // Do not truncate away a qualification or boundary.
  if (Buffer.byteLength(text) <= maxBytes) return text;
}

// Only a final, stateless chat-completions-shaped fixture. No attempt to
// identify the current input inside a flattened prompt, history or tool loop.
function currentInput(event, binding) {
  const body = event?.payload;
  if (event?.runtime !== "embedded" || event.requestKind !== "turn" ||
      event.provider !== binding.modelProviderId || event.model !== binding.modelId ||
      !exact(body, ["model", "messages", "store"]) || body.model !== event.model ||
      body.store !== false || !Array.isArray(body.messages) ||
      !Array.isArray(event.messages) || event.contextSpans?.length) return;
  const last = body.messages.at(-1);
  const source = event.messages.at(-1);
  if (!exact(last, ["role", "content"]) || last.role !== "user" ||
      typeof last.content !== "string" || !last.content.trim() ||
      source?.role !== "user" || source.content !== last.content ||
      source.provenance?.kind !== "external_user" ||
      source.__openclaw?.senderIsOwner !== true ||
      source.__openclaw.modelPromptProjection !== undefined ||
      last.content.includes("Observatory ·")) return;
  return last;
}

// The SDK omits turnTainted from before_model_request. Correlate a clean
// build with ONE request; this is not a substitute for checking both scopes.
export function makeHooks(binding, read, now = () => performance.now()) {
  const pending = new Map();
  function check(_event, ctx) {
    const run = ctx?.runId;
    if (typeof run !== "string" || !run.trim() || run.length > 160) return;
    pending.delete(run);
    try {
      if (ctx.turnTainted !== false || !ctx.hookInvocation || !eligible(ctx, binding)) return;
      const start = now();
      for (const [key, until] of pending) if (until <= start) pending.delete(key);
      if (pending.size < 64) pending.set(run, start + 5000);
    } catch {
      return;
    }
  }

  const scope = Object.freeze({ ...binding, purpose: "synthetic_request_v1" });
  function attach(event, ctx) {
    try {
      const until = pending.get(ctx?.runId);
      if (!pending.delete(ctx?.runId) || now() >= until) return;
      const last = currentInput(event, binding);
      if (!last || !eligible(ctx, binding)) return;
      // Synchronous fixture only: no network, background work or cached grants.
      const reply = read(scope);
      const block = render(reply, scope);
      if (!block || !eligible(ctx, binding) || now() >= until || reply.expiresAt <= Date.now()) return;
      const messages = event.payload.messages.slice();
      messages[messages.length - 1] = { ...last, content: block + "\n\n" + last.content };
      return { payload: { ...event.payload, messages } };
    } catch {
      return;
    }
  }
  return { check, attach };
}
