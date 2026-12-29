import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal, syntheticRead } from "./fixture.js";
import { makeHooks } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:pilot2" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || config.data.mode !== "synthetic") return;
    const hooks = makeHooks(rehearsal, syntheticRead);
    api.on("before_prompt_build", hooks.check, { timeoutMs: 500 });
    api.on("before_model_request", hooks.attach, { timeoutMs: 500 });
  },
});
