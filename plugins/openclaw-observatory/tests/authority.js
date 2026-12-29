// Diagnostic entry used only by authority_rehearsal.py in a disposable CLI home.
// Never supply an audience, identity, request selector or input provenance.
import { appendFileSync } from "node:fs";
import { join } from "node:path";
import { makeHooks } from "../reader.js";
import { rehearsal } from "../fixture.js";

function current(ctx) {
  if (typeof ctx.assertMemoryAudienceCurrent !== "function") return false;
  try {
    ctx.assertMemoryAudienceCurrent();
    return true;
  } catch { return false; }
}

export default {
  id: "observatory", name: "Authority diagnostic",
  register(api) {
    const record = facts => appendFileSync(join(process.env.HOME, "facts"), JSON.stringify(facts) + "\n");
    const hooks = makeHooks(rehearsal, () => { record({ unexpectedRead: true }); });
    record({ registered: true });
    for (const hook of ["before_prompt_build", "before_model_request"]) {
      api.on(hook, async (event, ctx) => {
        const before = current(ctx);
        await new Promise(resolve => setTimeout(resolve, 5));
        const after = current(ctx);
        const audience = ctx.memoryAudience?.kind ?? "none";
        const bound = ctx.memoryAudience?.agentId === ctx.agentId && ctx.agentId === "rook";
        const request = hook === "before_model_request";
        record({ hook, audience, bound, before, after,
          direct: ctx.channelContext?.chat?.type === "direct",
          external: ctx.inputProvenance?.kind === "external_user",
          owner: request && event.messages?.at(-1)?.__openclaw?.senderIsOwner === true });
        if (!request) return hooks.check(event, ctx);
        await hooks.attach(event, ctx);
        // Public fixed test string, never card data. Check actual replacement at the recorder.
        if (before && after && bound && audience === "owner-private" &&
            event.runtime === "embedded" && event.requestKind === "turn" &&
            event.provider === rehearsal.modelProviderId && event.model === rehearsal.modelId) {
          const messages = event.payload.messages.slice();
          const last = messages.at(-1);
          if (last.role !== "user" || !last.content.endsWith("Paper bird?")) return;
          messages[messages.length - 1] = { ...last, content: "permission-canary " + last.content };
          return { payload: { ...event.payload, messages } };
        }
      });
    }
  },
};
