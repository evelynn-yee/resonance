import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal } from "./fixture.js";
import { activeHooks } from "./active.js";
import { identityHooks } from "./identity.js";
import { profileHook } from "./authority.js";
import { linkedHooks } from "./linked.js";
import { linkedSocket, activeSocket, identitySocket, socketReader } from "./transport.js";
import { makeHooks } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:pilot7" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || !config.data.mode || config.data.mode === "off") return;
    const { mode, instance, discord } = config.data;
    const mapped = mode === "synthetic-identity" || mode === "linked";
    if (mapped !== (instance !== undefined) || (discord !== undefined && !mapped)) return;
    // A missing recall socket must not bring previously filtered claims back.
    if (mode === "linked" && config.data.reviewedProfile) {
      api.registerHook("agent:bootstrap", profileHook(config.data.reviewedProfile), {
        name: "observatory-reviewed-profile", description: "Project exact operator-reviewed workspace directives" });
    }
    const prefix = mode === "linked" ? "OBSERVATORY_LINK" : "OBSERVATORY_REHEARSAL";
    const path = process.env[prefix + "_SOCKET"], token = process.env[prefix + "_TOKEN"];
    if (!path || !token) return;
    const hooks = mode === "linked"
      ? linkedHooks(instance, linkedSocket(path, token), { discord })
      : mode === "synthetic-identity"
      ? identityHooks(instance, identitySocket(path, token), match =>
          api.logger?.debug?.(match ? "Observatory identity linked" : "Observatory identity unlinked"), { discord })
      : mode === "synthetic-active"
      ? activeHooks(activeSocket(path, token))
      : makeHooks(rehearsal, socketReader(path, token));
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    api.on("before_model_request", hooks.attach, { timeoutMs: 500 });
  },
});
