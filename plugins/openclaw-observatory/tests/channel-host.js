// Version-pinned test host, not a Gateway or an SDK promise of a public registry loader.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { setRuntimeConfigSnapshot } from "openclaw/plugin-sdk/runtime-config-snapshot";

const { HOME, OPENCLAW_ROOT, OPENCLAW_STATE_DIR, OPENCLAW_CONFIG_PATH } = process.env;
assert.equal(process.cwd(), HOME);
assert.equal(OPENCLAW_STATE_DIR, join(HOME, "state"));
assert.equal(OPENCLAW_CONFIG_PATH, join(OPENCLAW_STATE_DIR, "openclaw.json"));
const cfg = JSON.parse(readFileSync(OPENCLAW_CONFIG_PATH));
assert.match(cfg.models.providers["fixture-only"].baseUrl, /^http:\/\/127\.0\.0\.1:\d+\/v1$/);
setRuntimeConfigSnapshot(cfg);
const dist = join(OPENCLAW_ROOT, "dist");
const loaders = readdirSync(dist).filter(f => /^loader-runtime-load-.*\.mjs$/.test(f) &&
  readFileSync(join(dist, f), "utf8").includes(",loadAndActivateRootPluginRegistry,"));
assert.equal(loaders.length, 1);
const { loadAndActivateRootPluginRegistry } = await import(join(dist, loaders[0]));
const registry = await loadAndActivateRootPluginRegistry({ config: cfg,
  workspaceDir: cfg.agents.defaults.workspace, throwOnLoadError: true });
const entry = registry.channels.find(c => c.plugin.id === "invented");
await entry.plugin.gateway.startAccount({ cfg });
// No long-lived daemon; the enclosing test discards the entire isolated store.
process.exit(0);
