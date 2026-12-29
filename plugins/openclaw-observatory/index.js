import { buildJsonPluginConfigSchema, definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import manifest from "./openclaw.plugin.json" with { type: "json" };
import { rehearsal, syntheticRead } from "./fixture.js";
import { makePromptHook } from "./reader.js";

const schema = buildJsonPluginConfigSchema(manifest.configSchema, { cacheKey: "observatory:pilot1" });

export default definePluginEntry({
  id: manifest.id,
  name: manifest.name,
  description: manifest.description,
  configSchema: () => schema,
  register(api) {
    const config = schema.safeParse(api.pluginConfig ?? {});
    if (!config.success || config.data.mode !== "synthetic") return;
    api.on("before_prompt_build", makePromptHook(rehearsal, syntheticRead), { timeoutMs: 500 });
  },
});
