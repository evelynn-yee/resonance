import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { profileHook } from "./authority.js";
import { unifiedHooks } from "./linked.js";
import { captureSocket, unifiedSocket } from "./transport.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:notebook1" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || config.data.mode !== "unified") return;
    const { instance, discord, capture, episodes, reviewedProfile,
      readTimeoutMs = manifest.configSchema.properties.readTimeoutMs.default } = config.data;
    if (!instance || (episodes === true && capture !== true)) return;
    // A missing recall socket must not bring previously filtered claims back.
    if (reviewedProfile) {
      api.registerHook("agent:bootstrap", profileHook(reviewedProfile), {
        name: "observatory-reviewed-profile", description: "Project exact operator-reviewed workspace directives" });
    }
    const path = process.env.OBSERVATORY_LINK_SOCKET, token = process.env.OBSERVATORY_LINK_TOKEN;
    if (!path || !token) return;
    let observe;
    if (capture === true) {
      const socket = process.env.OBSERVATORY_CAPTURE_SOCKET, secret = process.env.OBSERVATORY_CAPTURE_TOKEN;
      if (socket && secret && socket !== path && secret !== token) {
        try { observe = captureSocket(socket, secret); } catch { /* Invalid writer settings disable only capture. */ }
      }
    }
    const hooks = unifiedHooks(instance, unifiedSocket(path, token, readTimeoutMs), { discord, capture, episodes, observe });
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    // Leave time to validate and project after the socket deadline.
    api.on("before_model_request", hooks.attach, { timeoutMs: readTimeoutMs + 200 });
    api.on("agent_end", hooks.end);
    api.on("llm_input", hooks.boundary);
  },
});
