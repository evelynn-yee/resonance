// No manufactured context, alternate selector or synthetic audience. Record facts, not prompts.
import { appendFileSync } from "node:fs";
import { join } from "node:path";
import { rehearsal } from "../fixture.js";
import { makeHooks } from "../reader.js";
import { socketReader } from "../transport.js";

const record = row => appendFileSync(join(process.env.HOME, "events"), JSON.stringify(row) + "\n");
export default {
  id: "observatory", name: "Channel probe",
  register(api) {
    const read = socketReader(join(process.env.HOME, "reader.sock"), process.env.OBS_TOKEN);
    const hooks = makeHooks(rehearsal, scope => { record({ read: true }); return read(scope); });
    for (const hook of ["before_prompt_build", "before_model_request"]) {
      api.on(hook, async (event, ctx) => {
        const request = hook === "before_model_request";
        const { sender, chat } = ctx.channelContext;
        ctx.assertMemoryAudienceCurrent();
        const result = request ? await hooks.attach(event, ctx) : hooks.check(event, ctx);
        ctx.assertMemoryAudienceCurrent();
        record({ hook, audience: ctx.memoryAudience.kind, bound: ctx.memoryAudience.agentId === "rook",
          matches: Object.entries(rehearsal).every(([k, v]) => ctx[k] === v),
          sender: sender.id, chat: chat.id, type: chat.type,
          consistent: ctx.senderId === sender.id && ctx.chatId === chat.id && ctx.channelId === chat.id &&
            ctx.accountId === rehearsal.accountId && ctx.channel === rehearsal.channel,
          provenance: ctx.inputProvenance?.kind ?? null,
          ...(request && { owner: event.messages.at(-1)?.__openclaw?.senderIsOwner === true,
            source: event.messages.at(-1)?.provenance?.kind ?? null,
            streaming: event.payload.stream === true, storeDisabled: event.payload.store === false }),
        });
        return result;
      });
    }
  },
};
