import { rehearsal } from "../fixture.js";

// Only this invented channel attests the extra chat.type field.
export function host() {
  return {
    ...rehearsal,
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
