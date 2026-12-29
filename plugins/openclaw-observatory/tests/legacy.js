// Reproduce the old prompt path as a negative control, never register it in the plugin.
import { eligible, render } from "../reader.js";

export function makeLegacyControl(binding, read, timeoutMs = 200) {
  const scope = Object.freeze({ ...binding, purpose: "synthetic_prompt_v1" });
  return async function beforePromptBuild(_event, ctx) {
    let timer;
    try {
      if (!ctx?.hookInvocation || !eligible(ctx, binding)) return;
      const controller = new AbortController();
      const timeout = new Promise(resolve => {
        timer = setTimeout(() => { controller.abort(); resolve(); }, timeoutMs);
      });
      // Neither the prompt nor the history crosses the reader boundary.
      const reply = await Promise.race([read(scope, controller.signal), timeout]);
      if (controller.signal.aborted || !reply) return;
      const result = render(reply, scope);
      if (result && eligible(ctx, binding)) return { prependContext: result };
    } catch {
      // Never log a denied payload, conversation, exception text or credential.
      return;
    } finally {
      clearTimeout(timer);
    }
  };
}
