import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { initializeGlobalHookRunner, resetGlobalHookRunner } from "openclaw/plugin-sdk/hook-runtime";
import { resolveAgentHarnessBeforePromptBuildResult as build } from "openclaw/plugin-sdk/agent-harness-runtime";
import { makePromptHook } from "../reader.js";
import { rehearsal } from "../fixture.js";
import { host, audience } from "./support.js";

test("disposable Observatory revisions → SDK prompt; history is a separate copy", {
  skip: !process.env.REHEARSAL_CARDS && "use scripts/test-openclaw for the Python producer",
}, async t => {
  const snapshots = JSON.parse(readFileSync(process.env.REHEARSAL_CARDS, "utf8"));
  let cards;
  const handle = makePromptHook(rehearsal, async scope => ({
    scope, cards, expiresAt: Date.now() + 10000,
  }));
  initializeGlobalHookRunner({ typedHooks: [{
    hookName: "before_prompt_build", pluginId: "observatory",
    handler: (event, ctx) => handle(event, { ...ctx, ...audience() }),
  }] });
  t.after(() => resetGlobalHookRunner());

  const assemble = async (index, messages = []) => {
    cards = snapshots[index];
    const result = await build({ ctx: host(), prompt: "Check in?", messages,
      developerInstructions: "Existing policy." });
    assert.doesNotMatch(result.prompt, /Pending|Different subject/);
    return result.prompt;
  };
  assert.equal(await assemble(0), "Check in?");
  const first = await assemble(1);
  assert.match(first, /One question/);
  const corrected = await assemble(2);
  assert.match(corrected, /Two options/);
  assert.doesNotMatch(corrected, /One question/);
  const stale = [{ role: "user", content: "Summary: prefers One question" }];
  const withdrawn = await assemble(3, stale);
  assert.doesNotMatch(withdrawn, /One question|Two options/);
  assert.match(withdrawn, /Keep sketches private/);
  assert.match(withdrawn, /Paper gears/);
  // Negative control: dropping the plugin contribution cannot erase host history.
  assert.match(stale[0].content, /One question/);
});
