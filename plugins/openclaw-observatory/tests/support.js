// Synthetic WebChat metadata. The SDK supplies the hook invocation lifetime.
export function host() {
  return {
    agentId: "rook", sessionKey: "agent:rook:main", sessionId: "00000000-0000-4000-8000-000000000001",
    runId: "rehearsal-1", turnTainted: false, trigger: "user",
    channel: "webchat", messageProvider: "webchat", inputProvenance: { kind: "external_user" },
    channelContext: { sender: { id: "kit" }, chat: { id: "kit", type: "direct" } },
  };
}

export function request(content = "What now?", ctx = host()) {
  const user = { role: "user", content };
  const model = "no-inference";
  return {
    runtime: "embedded", requestKind: "turn", provider: "fixture-only", model,
    messages: [{ ...user, provenance: ctx.inputProvenance, __openclaw: {
      senderIdentity: { type: "profile", id: "kit" }, senderId: "kit",
      requesterOrigin: { operatorProfileId: "kit", sessionKey: ctx.sessionKey, messageProvider: "webchat", chatType: "direct" },
    } }],
    payload: { model, store: false, messages: [{ role: "system", content: "Policy." }, user] },
  };
}
