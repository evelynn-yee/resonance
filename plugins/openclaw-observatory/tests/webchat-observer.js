// Test-only facts. No prompt text, credentials, card grant, or context rewrite.
import { appendFileSync } from "node:fs";
import { join } from "node:path";
import adapter from "../adapter.js";
import { makeHooks } from "../reader.js";
import { rehearsal } from "../fixture.js";

export default {
  id: "observatory", name: "WebChat evidence",
  register(api) {
    const record = data => appendFileSync(join(process.env.HOME, "facts"), JSON.stringify(data) + "\n");
    // Register the packaged adapter beside this test-only metadata observer.
    adapter.register({ registerHook: (...args) => api.registerHook(...args), pluginConfig: api.pluginConfig, on: (...args) => api.on(...args),
      logger: { debug: status => record({ status }) } });
    const hooks = makeHooks(rehearsal, () => record({ unexpectedRead: true }));
    for (const hook of ["before_prompt_build", "before_model_request"]) {
      api.on(hook, async (event, ctx) => {
        const final = hook === "before_model_request";
        const last = final ? event.messages.at(-1) : undefined;
        const meta = last?.__openclaw;
        const origin = meta?.requesterOrigin;
        if (ctx.memoryAudience) ctx.assertMemoryAudienceCurrent();
        if (final) await hooks.attach(event, ctx);
        else hooks.check(event, ctx);
        if (ctx.memoryAudience) ctx.assertMemoryAudienceCurrent();
        record({ hook, channel: ctx.channel, key: ctx.sessionKey, run: ctx.runId,
          trigger: ctx.trigger, job: Boolean(ctx.jobId), audience: ctx.memoryAudience?.kind,
          provenance: ctx.inputProvenance?.kind, source: last?.provenance?.kind,
          sourceTool: last?.provenance?.sourceTool, from: last?.provenance?.sourceSessionKey, agent: ctx.agentId,
          conflict: final && [ctx.senderId, ctx.channelContext?.sender?.id].some(id => id != null && id !== meta?.senderId),
          owner: meta?.senderIsOwner === true, sender: meta?.senderId,
          profile: meta?.senderIdentity?.type === "profile" ? meta.senderIdentity.id : undefined,
          requester: origin?.operatorProfileId, direct: origin?.chatType === "direct",
          sameRoute: origin?.sessionKey === ctx.sessionKey && origin?.messageProvider === "webchat",
          storeDisabled: event.payload?.store === false });
      });
    }
  },
};
