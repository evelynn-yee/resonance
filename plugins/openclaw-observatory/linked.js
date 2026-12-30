// One lookup per eligible request. Do not rewrite source messages or saved history.
import { createHash } from 'node:crypto';
import { isDeepStrictEqual as equal } from 'node:util';
import { formatUnified } from './current-cards.js';
import { exact } from './reader.js';
import { boundHooks, conversation } from './identity.js';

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
function cleanText(raw, role = 'user', peer = false) {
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
  if (value.trim() && !wrapped.test(value) && !stamp.test(value)) return value;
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
  if (cue.length <= 2000) return cue;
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
  return { ...event, messages: history.slice(0, i + 1), toolFollowup: !!tail.length };
}

const digest = value => createHash('sha256').update(value).digest('hex');

function turnLock({pair, messageId, input}) {
  const { provider, model, key, value } = input;
  return { pair, messageId, provider, model, key, digest: digest(value), mention: digest(input.mentionCue ?? ''),
    observation: input.observation, cleanDigest: input.cleanDigest };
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

function observation(source, ctx, origin, pair) {
  if (!externalHuman(source, ctx, origin, pair)) return;
  const { channel, sessionKey, sessionId, runId } = ctx;
  const meta = source.__openclaw;
  const value = cleanText(text(source.content));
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

export function unifiedHooks(instance, post, options = {}) {
  const capture = options.capture === true && typeof options.observe === 'function';
  const sent = new Set(), sending = new Set(), unconfirmed = new Map();
  return boundHooks(instance, {
    frame: turnFrame, lock: turnLock,
    current(event, ctx, origin, pair) {
      const peer = pair.sender.kind === 'agent';
      const input = currentInput(event, ctx);
      if (input) {
        input.cue = cleanText(input.value, 'user', peer)?.trim();
        if (!input.cue) return;
        input.mentionCue = priorExchange(event, input, ctx, origin, pair, options.discord);
        if (capture) {
          const record = observation(event.messages.at(-1), ctx, origin, pair);
          if (record) {
            input.observation = record.event;
            input.cleanDigest = digest(record.text);
          }
        }
      }
      return input;
    },
    lookup(pair, input) {
      // A UTF-16 suffix can begin in the middle of a surrogate pair.
      const request = { ...pair, cue: input.cue.slice(-2000).replace(/^[\udc00-\udfff]/u, '') };
      if (input.mentionCue) request.mentionCue = input.mentionCue;
      return post(request);
    },
    async observe(source, ctx, lock, origin, binding) {
      const data = observation(source, ctx, origin, lock.pair);
      if (!capture || !data || digest(data.text) !== lock.cleanDigest || data.event !== lock.observation ||
          sent.has(data.event) || sending.has(data.event) || sending.size >= 64) return;
      // Retry after a missing receipt only for the same original mapping and
      // text. Do not retain the binding or the source outside the turn.
      const attempt = digest(binding + lock.cleanDigest);
      if (unconfirmed.has(data.event) && unconfirmed.get(data.event) !== attempt) return;
      unconfirmed.set(data.event, attempt);
      if (unconfirmed.size > 256) unconfirmed.delete(unconfirmed.keys().next().value);
      sending.add(data.event);
      try {
        const receipt = await options.observe({ ...lock.pair, ...data, binding });
        if (!exact(receipt, ['accepted']) || receipt.accepted !== true) return;
        unconfirmed.delete(data.event);
        sent.add(data.event);
        if (sent.size > 256) sent.delete(sent.values().next().value);
      } finally { sending.delete(data.event); }
    },
    finish(reply, event, input) {
      const block = formatUnified(reply, visible(event.payload, input.key));
      if (block === undefined) return;
      const captureBinding = capture ? reply.binding : undefined;
      if (!block) return { captureBinding };
      const items = event.payload[input.key].slice(), last = items[input.index];
      const value = block + '\n\n' + input.value;
      const content = typeof last.content === 'string' ? value : [{ ...last.content[0], text: value }];
      items[input.index] = { ...last, content };
      return { projection: { payload: { ...event.payload, [input.key]: items } }, captureBinding };
    },
  }, options);
}
