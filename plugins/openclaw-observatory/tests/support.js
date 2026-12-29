import { rehearsal } from "../fixture.js";

// Only this invented channel attests the extra chat.type field.
export function host() {
  return {
    ...rehearsal,
    runId: "rehearsal-1", turnTainted: false,
    trigger: "user",
    inputProvenance: { kind: "external_user" },
    channelContext: { sender: { id: "kit" }, chat: { id: "kit", type: "direct" } },
  };
}

// A test double, never a host-minted memory grant.
export function audience() {
  return {
    memoryAudience: { kind: "owner-private", agentId: "rook" },
    assertMemoryAudienceCurrent() {},
  };
}

export function turn() {
  return { ...host(), ...audience(), hookInvocation: { assertActive() {} } };
}

export function request(content = "What now?") {
  const { modelProviderId: provider, modelId: model } = rehearsal;
  const user = { role: "user", content };
  return {
    runtime: "embedded", requestKind: "turn", provider, model,
    messages: [{ ...user, provenance: { kind: "external_user" }, __openclaw: { senderIsOwner: true } }],
    payload: { model, store: false, messages: [{ role: "system", content: "Policy." }, user] },
  };
}
