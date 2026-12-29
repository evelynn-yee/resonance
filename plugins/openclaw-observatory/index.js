import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal } from "./fixture.js";
import { activeHooks } from "./active.js";
import { activeSocket, socketReader } from "./transport.js";
import { makeHooks } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:pilot3" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || !["synthetic", "synthetic-active"].includes(config.data.mode)) return;
    const { OBSERVATORY_REHEARSAL_SOCKET: path, OBSERVATORY_REHEARSAL_TOKEN: token } = process.env;
    if (!path || !token) return;
    const hooks = config.data.mode === "synthetic-active"
      ? activeHooks(activeSocket(path, token))
      : makeHooks(rehearsal, socketReader(path, token));
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    api.on("before_model_request", hooks.attach, { timeoutMs: 500 });
  },
});
