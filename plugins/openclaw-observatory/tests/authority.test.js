import test from 'node:test';
import assert from 'node:assert/strict';
import { profileHook, projectProfile } from '../authority.js';

const broad = 'Never share personal details outside DMs.';
const narrow = 'Keep the play in DMs.';
test('authority: operator decision, not topic, order or repetition, determines standing', () => {
  const mixed = [broad, narrow, broad, 'Always ' + narrow].join('\r\n');
  assert.equal(projectProfile(mixed, [narrow, 'Old instruction']), narrow);
  assert.equal(projectProfile(mixed, [broad]), broad);
  assert.equal(projectProfile(mixed, []), '');
  assert.equal(projectProfile(narrow + ' Unless asked.', [narrow]), '');
});
test('authority: never edit disk, personal or shared profiles, peers or other workspace instructions', () => {
  const hook = profileHook({ agentId:'rook', directives:[narrow] });
  const file = { name:'USER.md',path:'/work/USER.md',missing:false,content:narrow+'\n'+broad };
  const bootstrapFiles = [file, {...file, path:'/other/USER.md'}, {...file, origin:{kind:'personal'}},
    {...file, missing:true}, {...file, name:'AGENTS.md'}, {...file, name:'MEMORY.md'}];
  const event = { type:'agent',action:'bootstrap',context:{agentId:'owl',workspaceDir:'/work',bootstrapFiles} };
  hook(event);
  assert.equal(event.context.bootstrapFiles, bootstrapFiles);
  event.context.agentId = 'rook';
  hook(event);
  assert.equal(event.context.bootstrapFiles[0].content,narrow);
  assert.ok(file.content.includes(broad));
  assert.deepEqual(event.context.bootstrapFiles.slice(1),bootstrapFiles.slice(1));
});
