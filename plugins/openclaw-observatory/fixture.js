// No real transport, provider, credentials, configurable identities or user text.
export const rehearsal = Object.freeze({
  agentId: "rook",
  sessionKey: "agent:rook:invented:direct:kit",
  sessionId: "00000000-0000-4000-8000-000000000001",
  channel: "invented",
  messageProvider: "invented",
  accountId: "paper-stage",
  channelId: "kit",
  chatId: "kit",
  senderId: "kit",
  modelProviderId: "fixture-only",
  modelId: "no-inference",
});

export async function syntheticRead(scope) {
  return {
    scope,
    expiresAt: Date.now() + 10000,
    cards: {
      boundary: "Ask before sharing the puppets' sketches.",
      person: "Kit prefers one playful question at check-in.",
      relationship: "We sometimes take turns choosing the ending.",
      soul: "I am curious about making a clockwork moon.",
    },
  };
}
