import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal } from "./fixture.js";
import { activeHooks } from "./active.js";
import { identityHooks } from "./identity.js";
import { profileHook } from "./authority.js";
import { unifiedHooks } from "./linked.js";
import { captureSocket, unifiedSocket, activeSocket, identitySocket, socketReader } from "./transport.js";
import { makeHooks } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:episodes1" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || !config.data.mode || config.data.mode === "off") return;
    const { mode, instance, discord, capture, episodes } = config.data;
    const unified = mode === "unified";
    if ((capture === true && !unified) || (episodes === true && capture !== true)) return;
    const mapped = mode === "synthetic-identity" || unified;
    if (mapped !== (instance !== undefined) || (discord !== undefined && !mapped)) return;
    // A missing recall socket must not bring previously filtered claims back.
    if (unified && config.data.reviewedProfile) {
      api.registerHook("agent:bootstrap", profileHook(config.data.reviewedProfile), {
        name: "observatory-reviewed-profile", description: "Project exact operator-reviewed workspace directives" });
    }
    const prefix = unified ? "OBSERVATORY_LINK" : "OBSERVATORY_REHEARSAL";
    const path = process.env[prefix + "_SOCKET"], token = process.env[prefix + "_TOKEN"];
    if (!path || !token) return;
    let observe;
    if (unified && capture === true) {
      const socket = process.env.OBSERVATORY_CAPTURE_SOCKET, secret = process.env.OBSERVATORY_CAPTURE_TOKEN;
      if (socket && secret && socket !== path && secret !== token) {
        try { observe = captureSocket(socket, secret); } catch { /* Invalid writer settings disable only capture. */ }
      }
    }
    let hooks, requestTimeoutMs = 500;
    if (unified) {
      const readTimeoutMs = config.data.readTimeoutMs ?? manifest.configSchema.properties.readTimeoutMs.default;
      requestTimeoutMs = readTimeoutMs + 200; // Leave time to validate and project after the socket deadline.
      hooks = unifiedHooks(instance, unifiedSocket(path, token, readTimeoutMs), { discord, capture, episodes, observe });
    } else if (mode === "synthetic-identity") {
      hooks = identityHooks(instance, identitySocket(path, token), match =>
        api.logger?.debug?.(match ? "Observatory identity linked" : "Observatory identity unlinked"), { discord });
    } else if (mode === "synthetic-active") {
      hooks = activeHooks(activeSocket(path, token));
    } else if (mode === "synthetic") {
      hooks = makeHooks(rehearsal, socketReader(path, token));
    } else return;
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    api.on("before_model_request", hooks.attach, { timeoutMs: requestTimeoutMs });
    if (hooks.end) api.on("agent_end", hooks.end);
    if (hooks.boundary) api.on("llm_input", hooks.boundary);
  },
});
