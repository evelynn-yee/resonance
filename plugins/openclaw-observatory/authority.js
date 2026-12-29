// Optional, operator-reviewed one-line directives for one workspace profile.
// Never insert text that isn't also in the host's currently eligible USER.md.
import { resolve } from 'node:path';

export function projectProfile(content, reviewed) {
  const allowed = new Set(reviewed);
  const current = content.split(/\r?\n/);
  return [...new Set(current.filter(line => allowed.has(line) && line.trim() &&
    !/[\p{C}\p{Zl}\p{Zp}]/u.test(line)))].join('\n');
}

export function profileHook({ agentId, directives }) {
  const approved = [...directives];
  return event => {
    const ctx = event?.context;
    if (event?.type !== 'agent' || event.action !== 'bootstrap' || ctx?.agentId !== agentId ||
        typeof ctx.workspaceDir !== 'string' || !Array.isArray(ctx.bootstrapFiles)) return;
    const path = resolve(ctx.workspaceDir, 'USER.md');
    ctx.bootstrapFiles = ctx.bootstrapFiles.map(file => {
      if (file?.name !== 'USER.md' || file.missing || file.path !== path ||
          (file.origin && file.origin.kind !== 'agent-workspace') || typeof file.content !== 'string') return file;
      return { ...file, content: projectProfile(file.content, approved) };
    });
  };
}
