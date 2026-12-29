import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal } from "./fixture.js";
import { activeHooks } from "./active.js";
import { identityHooks } from "./identity.js";
import { activeSocket, identitySocket, socketReader } from "./transport.js";
import { makeHooks } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:pilot5" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || !["synthetic", "synthetic-active", "synthetic-identity"].includes(config.data.mode)) return;
    const { OBSERVATORY_REHEARSAL_SOCKET: path, OBSERVATORY_REHEARSAL_TOKEN: token } = process.env;
    if (!path || !token) return;
    const { mode, instance, discord } = config.data;
    if ((mode === "synthetic-identity") !== (instance !== undefined)) return;
    if (discord !== undefined && mode !== "synthetic-identity") return;
    const hooks = mode === "synthetic-identity"
      ? identityHooks(instance, identitySocket(path, token), match =>
          api.logger?.debug?.(match ? "Observatory identity linked" : "Observatory identity unlinked"), { discord })
      : mode === "synthetic-active"
      ? activeHooks(activeSocket(path, token))
      : makeHooks(rehearsal, socketReader(path, token));
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    api.on("before_model_request", hooks.attach, { timeoutMs: 500 });
  },
});
