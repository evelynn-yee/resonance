// A fictional channel drives the installed SDK with Discord-shaped input.
// No network Discord plugin, login, token, public endpoint or delivery.
import assert from "node:assert/strict";
import { defineStableChannelIngressIdentity } from "openclaw/plugin-sdk/channel-ingress-runtime";
import { resolveAgentRoute } from "openclaw/plugin-sdk/routing";

const channel = "discord", accountId = "paper-stage";
const identity = defineStableChannelIngressIdentity({
  key: "paper-id", normalize: id => id.trim(), sensitivity: "pii",
});

async function exercise(cfg, inbound) {
  const kit = "111111111111111111", fern = "222222222222222222";
  const dm = "333333333333333333", guild = "444444444444444444", room = "555555555555555555";
  const cases = [[kit, dm, "direct"], [kit, room, "channel"], [fern, room, "channel"], [kit, room, "channel", true]];
  for (const [i, [sender, chat, kind, isBot]] of cases.entries()) {
    const direct = kind === "direct", messageId = "66666666666666666" + i;
    const peer = { kind, id: direct ? sender : chat };
    const route = resolveAgentRoute({ cfg, channel, accountId, peer });
    const channelIngress = await inbound.ingress.resolve({
      channelId: channel, accountId, identity, subject: { stableId: sender }, conversation: peer,
      contextBinding: { agentId: route.agentId, sessionKey: route.sessionKey, messageId,
        inboundEventKind: "user_request", nativeChannelId: chat },
      event: { kind: "message", authMode: "inbound", mayPair: false },
      policy: { dmPolicy: "allowlist", groupPolicy: "allowlist" },
      allowFrom: [kit, fern], groupAllowFrom: [kit, fern], readStoreAllowFrom: async () => [],
    });
    assert.equal(channelIngress.ingress.admission, "dispatch");
    const ctxPayload = await inbound.buildContext({
      channelIngress, channel, accountId, messageId, timestamp: Date.now(),
      route: { ...route, routeSessionKey: route.sessionKey, dispatchSessionKey: route.sessionKey },
      from: direct ? `discord:${sender}` : `discord:channel:${chat}`,
      sender: { id: sender, name: "Finch", username: "Finch", isBot },
      conversation: { kind, id: chat, routePeer: peer, nativeChannelId: chat, spaceId: direct ? undefined : guild },
      reply: { to: direct ? `user:${sender}` : `channel:${chat}` },
      message: { rawBody: "Paper bird?", inboundEventKind: "user_request" },
      channelContext: { chat: { commandSource: "text", commandInvocationText: "Paper bird?" } },
    });
    const replies = [];
    const result = await inbound.dispatch({ cfg, channel, accountId, route, ctxPayload, replyPipeline: {},
      delivery: { preparePayload: payload => payload, async deliver(payload) {
        replies.push(payload.text);
        return { visibleReplySent: true, messageIds: ["r" + i] };
      }, onError(error) { throw error; } } });
    assert.equal(result.dispatched, true);
    assert.deepEqual(replies, ["Fold-" + i]);
  }
}

export default {
  id: "invented", name: "Offline Discord ingress",
  register(api) {
    const id = "invented";
    api.registerChannel({ plugin: {
      id, meta: { id, label: "Paper", selectionLabel: "Paper", docsPath: "/paper", blurb: "Offline" },
      capabilities: { chatTypes: ["direct", "group"] },
      config: { listAccountIds: () => [accountId], resolveAccount: () => ({ accountId, enabled: true, configured: true }) },
      gateway: { startAccount: ({ cfg }) => exercise(cfg, api.runtime.channel.inbound) },
    } });
  },
};
