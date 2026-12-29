// Run the unchanged reader in every case. The signed experiment is separate.
import { noStore, signedTurn } from "./signed-turn.js";
import { appendFileSync, readFileSync } from "node:fs";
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
    const profile = process.env.PAPER_PROFILE;
    let reads = 0;
    const signed = profile && signedTurn(readFileSync(join(process.env.HOME, "owner.pub")), scope => {
      reads++;
      return read(scope);
    });
    if (profile && profile !== "no-policy") api.on("before_model_request", noStore, { priority: 100 });
    for (const hook of ["before_prompt_build", "before_model_request"]) {
      api.on(hook, async (event, ctx) => {
        const request = hook === "before_model_request";
        const { sender, chat } = ctx.channelContext;
        ctx.assertMemoryAudienceCurrent();
        const result = request ? await hooks.attach(event, ctx) : hooks.check(event, ctx);
        if (result) throw Error("Unexpected baseline release");
        const before = reads;
        const candidate = signed && (request ? await signed.attach(event, ctx) : signed.check(event, ctx));
        ctx.assertMemoryAudienceCurrent();
        record({ hook, reads: reads - before, audience: ctx.memoryAudience.kind, bound: ctx.memoryAudience.agentId === "rook",
          matches: Object.entries(rehearsal).every(([k, v]) => ctx[k] === v),
          sender: sender.id, chat: chat.id, type: chat.type,
          consistent: ctx.senderId === sender.id && ctx.chatId === chat.id && ctx.channelId === chat.id &&
            ctx.accountId === rehearsal.accountId && ctx.channel === rehearsal.channel,
          provenance: ctx.inputProvenance?.kind ?? null,
          ...(request && { owner: event.messages.at(-1)?.__openclaw?.senderIsOwner === true,
            source: event.messages.at(-1)?.provenance?.kind ?? null,
            streaming: event.payload.stream === true, storeDisabled: event.payload.store === false }),
        });
        return candidate || undefined;
      });
    }
  },
};
