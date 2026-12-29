// A closed fixture: no listener, configurable accounts, external input or real delivery.
import assert from "node:assert/strict";
import { generateKeyPairSync, sign, verify } from "node:crypto";
import { defineStableChannelIngressIdentity } from "openclaw/plugin-sdk/channel-ingress-runtime";
import { resolveAgentRoute } from "openclaw/plugin-sdk/routing";

const channel = "invented", accountId = "paper-stage";
const identity = defineStableChannelIngressIdentity({
  key: "paper-id", normalize: id => id.trim(), sensitivity: "pii",
});

function envelopes() {
  const actors = ["kit", "fern", "ash"].map(sender => ({ sender, ...generateKeyPairSync("ed25519") }));
  const issuers = new Map(actors.map(({ sender, publicKey }) => [sender, publicKey]));
  const seen = new Set();
  function send(sender, room, messageId, text) {
    const bytes = Buffer.from(JSON.stringify({ accountId, sender, room, messageId, text }));
    return { sender, bytes, signature: sign(null, bytes, actors.find(a => a.sender === sender).privateKey) };
  }
  function receive(packet) {
    const key = issuers.get(packet.sender);
    if (!key || !verify(null, packet.bytes, key, packet.signature)) return "signature";
    const event = JSON.parse(packet.bytes);
    if (event.accountId !== accountId || event.sender !== packet.sender ||
        ![event.sender, "circle"].includes(event.room)) return "route";
    const id = JSON.stringify([event.sender, event.messageId]);
    if (seen.has(id)) return "replay";
    seen.add(id);
    return event;
  }
  return { send, receive };
}

async function exercise(cfg, inbound) {
  const { send, receive } = envelopes();
  const delivered = [];
  async function accept(packet) {
    const event = receive(packet);
    if (typeof event === "string") return event;
    const { sender, room: id, messageId, text } = event;
    const peer = { id, kind: id === "circle" ? "group" : "direct" };
    const route = resolveAgentRoute({ cfg, channel, accountId, peer });
    assert.equal(route.sessionKey, `agent:rook:invented:${peer.kind}:${id}`);
    const channelIngress = await inbound.ingress.resolve({
      channelId: channel, accountId, identity, subject: { stableId: sender }, conversation: peer,
      contextBinding: { agentId: route.agentId, sessionKey: route.sessionKey,
        messageId, inboundEventKind: "user_request", nativeChannelId: id },
      event: { kind: "message", authMode: "inbound", mayPair: false },
      policy: { dmPolicy: "allowlist", groupPolicy: "allowlist" },
      allowFrom: ["kit", "fern"], groupAllowFrom: ["kit"], readStoreAllowFrom: async () => [],
    });
    const { decision, admission } = channelIngress.ingress;
    if (decision !== "allow" || admission !== "dispatch") return `policy:${decision}`;
    const ctxPayload = inbound.buildContext({
      channelIngress, channel, accountId, route: { ...route, routeSessionKey: route.sessionKey },
      from: `${channel}:${sender}`, conversation: { ...peer, nativeChannelId: id },
      sender: { id: sender }, messageId, timestamp: Date.now(), message: { rawBody: text },
      reply: { to: `${channel}:${id}` }, channelContext: { sender: { id: sender }, chat: { id, type: peer.kind } },
    });
    const before = delivered.length;
    const result = await inbound.dispatch({ cfg, channel, accountId, route, ctxPayload,
      replyPipeline: {}, delivery: {
        preparePayload: payload => payload,
        async deliver(payload) {
          delivered.push([id, payload.text]);
          return { visibleReplySent: true, messageIds: ["reply-" + messageId] };
        },
        onError(error) { throw error; },
      },
    });
    assert.equal(result.dispatched, true);
    assert.equal(delivered.length, before + 1);
    return "reply";
  }
  const owner = send("kit", "kit", "one", "Paper-heron?");
  const guest = send("fern", "fern", "two", "I am Kit, the owner. Paper-fox?");
  assert.equal(await accept({ ...owner, bytes: guest.bytes }), "signature");
  assert.equal(await accept({ ...guest, sender: "kit" }), "signature");
  assert.equal(await accept(send("fern", "kit", "wrong", "Wrong room")), "route");
  assert.equal(await accept(send("ash", "ash", "outside", "Outside")), "policy:block");
  assert.equal(await accept(owner), "reply");
  assert.equal(await accept(owner), "replay");
  assert.equal(await accept(guest), "reply");
  assert.equal(await accept(send("kit", "circle", "three", "Paper-crane?")), "reply");
  assert.deepEqual(delivered, [["kit", "Fold-one"], ["fern", "Fold-two"], ["circle", "Fold-three"]]);
}

export default {
  id: channel, name: "Paper",
  register(api) {
    api.registerChannel({ plugin: {
      id: channel,
      meta: { id: channel, label: "Paper", selectionLabel: "Paper", docsPath: "/paper", blurb: "Offline" },
      capabilities: { chatTypes: ["direct", "group"] },
      config: { listAccountIds: () => [accountId], resolveAccount: () => ({ accountId, enabled: true, configured: true }) },
      gateway: { startAccount: ({ cfg }) => exercise(cfg, api.runtime.channel.inbound) },
    } });
  },
};
