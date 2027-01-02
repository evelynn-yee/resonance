// One lookup per eligible request. Do not rewrite source messages or saved history.
import { createHash } from 'node:crypto';
import { isDeepStrictEqual as equal } from 'node:util';
import { formatUnified } from './current-cards.js';
import { exact } from './reader.js';
import { boundHooks, conversation } from './identity.js';

const cueUnits = 2000; // UTF-16 units per cue, not the episode code point limit.
const receiptHistoryLimit = 256; // Per cache: acknowledged and unconfirmed events.

function text(content) {
  if (typeof content === 'string') return content;
  if (Array.isArray(content) && content.length === 1 && ['text', 'input_text'].includes(content[0]?.type) &&
      typeof content[0].text === 'string') return content[0].text;
}

// Strip only the pinned transport envelope, never infer identity from it.
// Check the entire source before truncating a cue, including on Discord.
const stamp = /^\[[A-Za-z]{3} \d{4}-\d\d-\d\d \d\d:\d\d [^\]\r\n]{1,40}\] /u;
const envelope = /^Conversation info: ⟦openclaw:ctx⟧\r?\n```json\r?\n(\{[^\r\n]{0,4096}\})\r?\n```\r?\n\r?\n/u;
const peerHeader = /^\[Inter-session message\] sourceSession=\S{1,160}(?: sourceChannel=\S{1,80})? sourceTool=sessions_send(?: sourceRelation=parent)? isUser=false\r?\nThis content was routed by OpenClaw from another session or internal tool\.[^\r\n]{1,320}\r?\n/u;
const wrapped = /Observatory ·|⟦openclaw:|\[\[OPENCLAW_INTERNAL_CONTEXT_|<active_memory_plugin>|^\s*(?:OpenClaw runtime context:|(?:Replied message|Forwarded message|Forwarded message context|Thread starter|Chat history since last reply|Reply chain|Thread context|Thread history|Reply context)\s*(?:\([^\r\n)]*\))?\s*:|Conversation info(?: \(untrusted metadata\))?:|Sender \(untrusted metadata\):|\[Inter-session message\]|\[Spawning-parent assignment\]|\[Current message - only)/imu;
function transportText(raw, role = 'user', peer = false) {
  if (!raw?.isWellFormed()) return;
  let value = raw;
  if (role === 'user') {
    // The timestamp can precede the routed header or the original words.
    value = value.replace(stamp, '');
    if (peer) value = value.replace(peerHeader, '').replace(stamp, '');
    const header = envelope.exec(value);
    if (header) {
      try { JSON.parse(header[1]); } catch { return; }
      value = value.slice(header[0].length);
    }
  }
  return value;
}
function cleanText(raw, role = 'user', peer = false) {
  const value = transportText(raw, role, peer);
  if (value?.trim() && !wrapped.test(value) && !stamp.test(value)) return value;
}

// The pinned embedded host inserts one user-role runtime carrier just before
// the current WebChat message. Only step over the exact host/wire pair. Never
// search backwards for a plausible exchange or treat wrapper text as proof.
function webchatCarrier(source, item) {
  return source?.role === 'user' && source.runtimeContextCarrier === true && exact(source.runtimeContext, []) &&
    Object.keys(source).every(k => ['role', 'content', 'timestamp', 'runtimeContext', 'runtimeContextCarrier'].includes(k)) &&
    typeof source.content === 'string' && source.content.startsWith('OpenClaw runtime context:\n') &&
    source.content.endsWith('\nEnd OpenClaw runtime context.') && exact(item, ['role', 'content']) &&
    item.role === 'user' && text(item.content) === source.content;
}

// A separate mention-only cue: one contiguous exchange, never an orphan
// assistant, summary, projection, tool argument, or different speaker's text.
function priorExchange(event, input, ctx, origin, pair, discord) {
  const history = event.messages, wire = event.payload[input.key];
  if (!externalHuman(history.at(-1), ctx, origin, pair)) return;
  const gap = ctx.channel === 'webchat' && webchatCarrier(history.at(-2), wire[input.index - 1]) ? 1 : 0;
  if (history.length < 3 + gap || input.index < 2 + gap) return;
  const user = history.at(-3 - gap);
  const prior = conversation(pair.observer.instance, { requestKind: 'turn', messages: [user] }, ctx, origin, discord);
  if (!equal(pair, prior) || !externalHuman(user, ctx, origin, prior)) return;
  const parts = [];
  for (const [offset, role] of [[2, 'user'], [1, 'assistant']]) {
    const source = history.at(-1 - gap - offset), item = wire[input.index - gap - offset];
    const read = m => {
      if (m?.role !== role || m.tool_calls || m.function_call || m.__openclaw?.modelPromptProjection !== undefined) return;
      if (typeof m.content === 'string') return m.content;
      if (Array.isArray(m.content) && m.content.every(c => (c?.type === 'text' ||
          c?.type === (role === 'assistant' ? 'output_text' : 'input_text')) && typeof c.text === 'string')) {
        return m.content.map(c => c.text).join('');
      }
    };
    const raw = read(source);
    if (!raw || raw !== read(item) || raw.includes('Observatory ·')) return;
    const value = cleanText(raw, role);
    if (!value) return;
    parts.push(value);
  }
  const cue = parts.join('\n');
  if (cue.length <= cueUnits) return cue;
}

// On a tool continuation revalidate the original user in BOTH histories.
// Do not move past a more recent user, system update or projected message.
function turnFrame(event, continued) {
  if (!Array.isArray(event?.messages)) return;
  const history = event.messages, i = history.findLastIndex(m => m.role === 'user');
  if (i < 0) return;
  const tail = history.slice(i + 1);
  if (tail.length && (!continued || !['toolResult', 'tool'].includes(tail.at(-1).role) ||
      tail.some(m => !['assistant', 'toolResult', 'tool'].includes(m.role)))) return;
  return { ...event, messages: history.slice(0, i + 1), toolFollowup: !!tail.length, toolTail: tail };
}

const digest = value => createHash('sha256').update(value).digest('hex');

// Embedded WebChat supplies prompt before any plugin prepends context. The
// generic harness can additionally supply the current transcript text and ID.
// Never recover an original by searching for an Active Memory delimiter.
function original(event, ctx) {
  if (ctx.channel !== 'webchat' || ctx.inputProvenance?.kind === 'inter_session') return;
  const body = cleanText(event?.prompt);
  if (!body || (event.currentUserMessage !== undefined && event.currentUserMessage !== body)) return;
  const id = event.currentUserMessageId;
  if (id !== undefined && (typeof id !== 'string' || !id.trim() || !id.isWellFormed())) return;
  return { length: body.length, digest: digest(body), id: id && digest(id),
    provider: ctx.modelProviderId, model: ctx.modelId };
}

function boundary({ prompt, provider, model }) {
  if (typeof prompt === 'string' && prompt.isWellFormed() && provider && model) {
    return { digest: digest(prompt), provider, model };
  }
}

// Only a complete, separately attested prepend is supported. A tool result,
// suffix, guessed wrapper or unmatched replay cannot select the cue.
function webchatInput(input, source, proof, receipt) {
  const projected = transportText(input.value);
  if (!proof || !projected || (proof.id && (typeof source.idempotencyKey !== 'string' ||
      digest(source.idempotencyKey) !== proof.id))) return;
  if (digest(projected) === proof.digest) return projected;
  const id = source.idempotencyKey;
  if (!receipt || receipt.digest !== digest(input.value) || receipt.provider !== input.provider ||
      receipt.model !== input.model || (proof.provider != null && proof.provider !== input.provider) ||
      (proof.model != null && proof.model !== input.model) ||
      typeof id !== 'string' || !id.trim() || !id.isWellFormed() || id.length > 512 ||
      !plainUser(source) || projected.length <= proof.length + 2 ||
      projected.slice(-proof.length - 2, -proof.length) !== '\n\n') return;
  const body = projected.slice(-proof.length);
  if (digest(body) !== proof.digest || projected.indexOf(body) !== projected.length - proof.length) return;
  input.enriched = { id: digest(id), projection: digest(projected) };
  return body;
}

function matchesReplay(source, replay, lock) {
  const body = text(source.content);
  return plainUser(source) && typeof source.idempotencyKey === 'string' &&
    digest(source.idempotencyKey) === lock.enriched.id && body?.isWellFormed() && digest(body) === lock.cleanDigest &&
    exact(replay, ['version', 'text']) && replay.version === 1 && typeof replay.text === 'string' &&
    replay.text.isWellFormed() && digest(replay.text) === lock.enriched.projection;
}

function turnLock({pair, messageId, input}) {
  const { provider, model, key, value } = input;
  return { pair, messageId, provider, model, key, digest: digest(value), mention: digest(input.mentionCue ?? ''),
    enriched: input.enriched, observation: input.observation, cleanDigest: input.cleanDigest };
}

function currentInput(event, ctx) {
  const body = event.payload;
  if (event.runtime !== 'embedded' || body?.store === true || body?.previous_response_id || body?.conversation ||
      event.contextSpans?.length || !body || (!!body.messages === !!body.input)) return;
  if (ctx.memoryAudience) ctx.assertMemoryAudienceCurrent();
  const key = body.messages ? 'messages' : 'input';
  const items = body[key];
  if (!Array.isArray(items)) return;
  const index = items.findLastIndex(m => m.role === 'user');
  if (index < 0) return;
  if (index !== items.length - 1) {
    if (!event.toolFollowup ||
        !(items.at(-1).role === 'tool' || items.at(-1).type === 'function_call_output') ||
        items.slice(index + 1).some(m => m.role != null ? !['assistant', 'tool'].includes(m.role) :
          !['function_call', 'function_call_output', 'reasoning'].includes(m.type))) return;
  } else if (event.toolFollowup) return;
  const last = items[index];
  const value = text(last?.content);
  if (last?.role !== 'user' || !value?.trim() || value.includes('Observatory ·') ||
      value !== text(event.messages.at(-1).content)) return;
  return { key, index, value, provider: event.provider, model: event.model };
}

// Inspect this request only. A previous projection may have fallen out of the
// window (or never been saved); a session-wide seen set would hide useful recall.
function visible(body, key) {
  const parts = [body.instructions, body.system, ...body[key].flatMap(m => [m?.content, m?.output])];
  return parts.flatMap(p => Array.isArray(p) ? p.map(c => c?.type === 'output_text' ? c.text : text([c])) : [text(p)])
    .filter(s => typeof s === 'string' && s);
}

// Reading the current cue does not authorize disclosing history or capture.
// In particular a Discord sender of unknown kind may read but cannot teach.
function externalHuman(source, ctx, origin, pair) {
  const { channel } = ctx;
  const p = source.provenance, meta = source.__openclaw, identity = meta?.senderIdentity;
  return p?.kind === 'external_user' && pair.sender.kind === 'human' && ctx.channelContext?.sender?.isBot !== true &&
    identity?.isBot !== true && meta?.senderIsBot !== true &&
    [p, ctx.inputProvenance, origin].every(o => o?.sourceChannel == null || o.sourceChannel === channel) &&
    (identity?.senderKind === 'human' || (channel !== 'discord' && identity?.senderKind == null));
}

function observation(source, ctx, origin, pair, originalText) {
  if (!externalHuman(source, ctx, origin, pair)) return;
  const { channel, sessionKey, sessionId, runId } = ctx;
  const meta = source.__openclaw;
  const value = originalText ?? cleanText(text(source.content));
  if (!value || value.length > 1600 || [...value].length > 800) return;
  const transport = meta?.transport;
  // WebChat may carry only the sending clients; there is no native
  // message ID in that shape. Identity is checked separately on both hooks.
  const clientsOnly = channel === 'webchat' && exact(transport, ['clients']) &&
    Array.isArray(transport.clients) && transport.clients.length > 0;
  if (transport && !clientsOnly && (transport.channel !== channel || typeof transport.messageId !== 'string' ||
      !transport.messageId.trim() || transport.messageId.length > 200)) return;
  const key = transport && !clientsOnly ? ['message', transport.messageId] : ['run', runId];
  return { text: value, event: digest(JSON.stringify([pair, channel, sessionKey, sessionId, ...key])) };
}

// An episode never falls back to a human-only write. Accept only literal,
// printable text, not host controls, private model channels or delivery tags.
const privateTag = /<\s*\/?\s*(?:think(?:ing)?|redacted_thinking|analysis|reasoning|reflection|scratchpad|internal|hidden|private|context|openclaw|assistant|system|developer|final|refusal|tool(?:call|result|use|response)?s?|function_call|active_memory_plugin)(?:\b|_)|<\||\|>/iu;
const control = /\[\[(?:reply_to|audio_as_voice|openclaw)|^\s*(?:(?:Reasoning|Thinking|Analysis|Tool (?:output|result)|MEDIA):|NO_REPLY\b|HEARTBEAT_OK\b|REPLY_SKIP\b|ANNOUNCE_SKIP\b)/imu;
function episodeText(value) {
  return !privateTag.test(value) && !control.test(value) && !/[\p{C}\p{Z}]/u.test(value.replace(/[ \n\r\t]/g, ''));
}

function plainUser(item) {
  // The caller already checked the role, text type and single-block shape.
  return Object.keys(item).every(k => ['role', 'content', 'timestamp', 'id', 'idempotencyKey', 'provenance', '__openclaw', 'type'].includes(k)) &&
    (item.type === undefined || item.type === 'message') &&
    (typeof item.content === 'string' || exact(item.content[0], ['type', 'text']));
}

// Bind the tool history actually present at dispatch. Only a continuation
// may extend it; retries cannot replace earlier messages. Retain no tool data.
function episodeProof(history, tail, previous) {
  if (!plainUser(history.at(-1))) return;
  const users = history.filter(m => m.role === 'user' && !m.runtimeContextCarrier).length;
  if (previous && (users !== previous.users || tail.length < previous.length ||
      digest(JSON.stringify(tail.slice(0, previous.length))) !== previous.digest)) return;
  if (tail.length === previous?.length) return previous;
  let needResult = false;
  for (const [i, m] of tail.entries()) {
    if (m.role === 'assistant') {
      if (needResult || (m.stopReason !== undefined && m.stopReason !== 'toolUse') ||
          (m.content !== undefined && !(Array.isArray(m.content) && m.content.some(c => c?.type === 'toolCall')) &&
            !m.tool_calls?.length && !m.function_call)) return;
      needResult = true;
    } else if (!i || !['toolResult', 'tool'].includes(m.role)) return;
    else needResult = false;
  }
  if (!needResult) return { users, length: tail.length, digest: digest(JSON.stringify(tail)) };
}

// Reject ambiguous projections rather than selecting plausible text from
// mixed blocks. In the pinned SDK even a text block can be commentary.
const replyKeys = new Set(['role', 'content', 'id', 'api', 'provider', 'model', 'responseId', 'responseModel',
  'usage', 'timestamp', 'phase', 'stopReason', 'status', 'finish_reason', 'finishReason']);
function finalReply(message, lock, runId) {
  if (message?.__openclaw !== undefined) {
    if (!runId || !exact(message.__openclaw, ['runId']) || message.__openclaw.runId !== runId) return;
    const { __openclaw, ...plain } = message;
    message = plain;
  }
  if (message?.role !== 'assistant' || Object.keys(message).some(k => !replyKeys.has(k)) ||
      (message.provider !== undefined && message.provider !== lock.provider) ||
      (message.model !== undefined && message.model !== lock.model) ||
      (message.phase !== undefined && message.phase !== 'final_answer') ||
      (message.status !== undefined && message.status !== 'completed') ||
      [message.stopReason, message.finish_reason, message.finishReason].some(v => v !== undefined && v !== 'stop')) return;
  let value = message.content;
  if (Array.isArray(value) && value.length === 1) {
    const [block] = value;
    if (!['text', 'output_text'].includes(block?.type)) return;
    if (exact(block, ['type', 'text', 'textSignature'])) {
      if (typeof block.textSignature !== 'string') return;
      const signature = JSON.parse(block.textSignature);
      if (signature?.v !== 1 || signature.phase !== 'final_answer' ||
          Object.keys(signature).some(k => !['v', 'id', 'phase'].includes(k))) return;
    } else if (!exact(block, ['type', 'text'])) return;
    value = block.text;
  }
  if (typeof value === 'string' && value.length <= 4000 && [...value].length <= 2000 &&
      cleanText(value, 'assistant') && episodeText(value)) return value;
}

// The pinned host strips punctuation from tool IDs for model dispatch,
// then restores the transcript IDs and non-model tool details at agent_end.
// Try that projection only on host-bound, complete, collision-free pairs.
function restoredTools(tail, runId) {
  const ids = new Set(), outstanding = new Map(), projected = [];
  for (const m of tail) {
    if (!runId || !exact(m.__openclaw, ['runId']) || m.__openclaw.runId !== runId) return;
    if (m.role === 'assistant' && m.stopReason === 'toolUse' && Array.isArray(m.content)) {
      if (outstanding.size) return;
      const content = [];
      for (const block of m.content) {
        if (block.type !== 'toolCall' || typeof block.id !== 'string') return;
        const id = block.id.replace(/[^A-Za-z0-9]/g, '');
        if (!id || ids.has(id)) return;
        ids.add(id);
        outstanding.set(block.id, { id, name: block.name });
        content.push({ ...block, id });
      }
      projected.push({ ...m, content });
    } else if (m.role === 'toolResult') {
      const call = outstanding.get(m.toolCallId);
      if (!call || call.name !== m.toolName) return;
      outstanding.delete(m.toolCallId);
      const { details, ...wire } = m;
      projected.push({ ...wire, toolCallId: call.id });
    } else return;
  }
  if (!outstanding.size) return projected;
}

function episode(source, ctx, lock, data, { event, index, replay, proof }) {
  const raw = text(source.content);
  // At agent_end the pinned WebChat host restores its hidden runtime
  // record *after* the replayed user. Never skip arbitrary custom records.
  const carrier = event.messages[index + 1];
  let start = index + 1;
  if (ctx.channel === 'webchat' && replay && carrier?.role === 'custom' &&
      carrier.customType === 'openclaw.runtime-context' && carrier.display === false &&
      carrier.details?.source === 'openclaw-runtime-context' && carrier.details.runtimeContextCarrier === true &&
      typeof source.idempotencyKey === 'string' && source.idempotencyKey &&
      carrier.details.beforeUserIdempotencyKey === source.idempotencyKey) start++;
  if ((event.runId !== undefined && event.runId !== ctx.runId) || !proof || !episodeText(data.text) || (replay ? raw !== data.text : digest(raw) !== lock.digest) ||
      event.messages.length !== start + proof.length + 1 || event.partial || event.refusal || event.truncated ||
      event.incomplete || event.final === false ||
      [event.stopReason, event.finish_reason, event.finishReason].some(v => v !== undefined && v !== 'stop') ||
      (event.status !== undefined && event.status !== 'completed')) return;
  const history = event.messages.slice(0, index + 1), tail = event.messages.slice(start, -1);
  if (!episodeProof(history, tail, proof)) {
    const projected = restoredTools(tail, ctx.runId);
    if (!projected || !episodeProof(history, projected, proof)) return;
  }
  const reply = finalReply(event.messages.at(-1), lock, ctx.runId);
  if (!reply) return;
  const { channel, sessionKey, sessionId, accountId, chatId } = ctx;
  const scope = [lock.pair, channel, sessionKey, sessionId];
  if (channel === 'discord') scope.push(accountId, chatId);
  return { thread: digest(JSON.stringify(scope)), reply };
}

export function unifiedHooks(instance, post, options = {}) {
  const episodes = options.episodes === true;
  const capture = options.capture === true && typeof options.observe === 'function' &&
    (options.episodes === undefined || typeof options.episodes === 'boolean');
  const sent = new Set(), sending = new Set(), unconfirmed = new Map();
  return boundHooks(instance, {
    frame: turnFrame, lock: turnLock, original, boundary, matchesReplay,
    current(event, ctx, origin, pair, { previous, proof, receipt }) {
      const peer = pair.sender.kind === 'agent';
      const input = currentInput(event, ctx);
      if (input) {
        const source = event.messages.at(-1);
        const body = ctx.channel === 'webchat' && !peer ? webchatInput(input, source, proof, receipt) :
          cleanText(input.value, 'user', peer);
        if (input.enriched && (!externalHuman(source, ctx, origin, pair) ||
            !plainUser(event.payload[input.key][input.index]))) return;
        input.cue = body?.trim();
        if (!input.cue) return;
        if (!input.enriched) input.mentionCue = priorExchange(event, input, ctx, origin, pair, options.discord);
        if (capture) {
          const record = observation(source, ctx, origin, pair, body);
          if (record) {
            input.observation = record.event;
            input.cleanDigest = digest(record.text);
            if (episodes && plainUser(event.payload[input.key][input.index]) && episodeText(record.text)) {
              try { input.captureProof = episodeProof(event.messages, event.toolTail, previous); }
              catch { /* Unsupported tool history disables capture, not recall. */ }
            }
          }
        }
      }
      return input;
    },
    lookup(pair, input) {
      // A UTF-16 suffix can begin in the middle of a surrogate pair.
      const request = { ...pair, cue: input.cue.slice(-cueUnits).replace(/^[\udc00-\udfff]/u, '') };
      if (input.mentionCue) request.mentionCue = input.mentionCue;
      return post(request);
    },
    async observe(source, ctx, lock, origin, binding, end) {
      const data = observation(source, ctx, origin, lock.pair);
      if (!capture || !data || digest(data.text) !== lock.cleanDigest || data.event !== lock.observation ||
          sent.has(data.event) || sending.has(data.event) || sending.size >= 64) return;
      const extra = episodes ? episode(source, ctx, lock, data, end) : undefined;
      if (episodes && !extra) return;
      const payload = { ...lock.pair, ...data, binding, ...extra };
      const body = JSON.stringify(payload);
      if (Buffer.byteLength(body) > 16384) return;
      // A missing receipt allows replay of the identical observation only.
      const attempt = digest(body);
      if (unconfirmed.has(data.event) && unconfirmed.get(data.event) !== attempt) return;
      unconfirmed.set(data.event, attempt);
      if (unconfirmed.size > receiptHistoryLimit) unconfirmed.delete(unconfirmed.keys().next().value);
      sending.add(data.event);
      try {
        const receipt = await options.observe(payload);
        if (!exact(receipt, ['accepted']) || receipt.accepted !== true) return;
        unconfirmed.delete(data.event);
        sent.add(data.event);
        if (sent.size > receiptHistoryLimit) sent.delete(sent.values().next().value);
      } finally { sending.delete(data.event); }
    },
    finish(reply, event, input) {
      const block = formatUnified(reply, visible(event.payload, input.key));
      if (block === undefined) return;
      const captureBinding = capture && (!episodes || input.captureProof) ? reply.binding : undefined;
      if (!block) return { captureBinding };
      const items = event.payload[input.key].slice(), last = items[input.index];
      const value = block + '\n\n' + input.value;
      const content = typeof last.content === 'string' ? value : [{ ...last.content[0], text: value }];
      items[input.index] = { ...last, content };
      return { projection: { payload: { ...event.payload, [input.key]: items } }, captureBinding };
    },
  }, options);
}
