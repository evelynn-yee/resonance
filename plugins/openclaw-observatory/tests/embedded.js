// Loaded ONLY in a disposable CLI home. The CLI has no private DM authority.
// Adapt exactly one scripted prompt for a loopback recorder, never a real route.
import { appendFileSync } from "node:fs";
import { join } from "node:path";
import { makeHooks } from "../reader.js";
import { rehearsal } from "../fixture.js";
import { socketReader } from "../transport.js";
import { host, audience } from "./support.js";

const { HOME, OBS_CASE, OBS_TOKEN } = process.env;
const record = name => appendFileSync(join(HOME, "events"), name + "\n");
const read = socketReader(join(HOME, "reader.sock"), OBS_TOKEN);
const prompt = `Paper studio ${OBS_CASE} visible-canary?`;

function scriptedInput(event, binding) {
  const body = event.payload;
  if (event.runtime !== "embedded" || event.requestKind !== "turn" || event.contextSpans?.length ||
      event.provider !== binding.modelProviderId || event.model !== binding.modelId ||
      body.model !== event.model || body.stream !== true ||
      Object.keys(body).some(k => !["model", "messages", "stream", "stream_options", "tools",
        "tool_choice", "max_completion_tokens"].includes(k))) return;
  const last = body.messages.at(-1), source = event.messages.at(-1);
  if (last.role === "user" && source.role === "user" && source.content === last.content &&
      source.__openclaw?.senderIsOwner === true && !source.__openclaw.modelPromptProjection &&
      last.content.replace(/^\[[^\]\n]{1,50}\] /, "") === prompt) return last;
}

function simulate(ctx) {
  if (OBS_CASE === "unattested") return ctx;
  const { channel, messageProvider, accountId, channelId, chatId, senderId,
    channelContext, inputProvenance } = host();
  return { ...ctx, channel, messageProvider, accountId, channelId, chatId, senderId,
    channelContext, inputProvenance, ...audience() };
}

export default {
  id: "observatory", name: "Observatory test adapter",
  register(api) {
    const hooks = makeHooks(rehearsal, scope => { record("read"); return read(scope); },
      undefined, scriptedInput);
    api.on("before_prompt_build", (event, ctx) => {
      record("build");
      if (event.prompt === prompt) hooks.check(event, simulate(ctx));
    }, { timeoutMs: 500 });
    api.on("before_model_request", (event, ctx) => {
      record("request");
      const proof = simulate(ctx);
      if (OBS_CASE === "handoff") proof.channelContext.chat.type = "group";
      return hooks.attach(event, proof);
    }, { timeoutMs: 500 });
  },
};
