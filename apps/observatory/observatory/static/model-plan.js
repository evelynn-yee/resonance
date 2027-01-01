// Offline only. No storage, network, credential field or auto-apply.
const roles = {
  embedding: 'Vector search · may receive human text, cards and approved live cues',
  interpretation: 'Write an interpretation from a report or conversation',
  classification: 'Decide whether exchanges belong to the same episode',
  salience: 'Score importance and redundancy in context',
  fit_review: 'Compare a proposed reading with the original and check safety',
  organization: 'Group related journal passages',
  reflection: 'Draft journal passages and basic card answers',
  evidence_review: 'Check evidence, missing exceptions and direction of change',
  consolidation: 'Select and compare learned themes',
  authored_comparison: 'Optional comparison of owner descriptions and themes',
};
const limits = {context:[512,131072],tokens:[16,32768],timeout:[.1,180],temperature:[0,2],top_p:[0,1],top_k:[0,1000],seed:[0,2147483647]};
const get = id => document.getElementById(id);
function node(parent, tag, text = '') {
  const el = document.createElement(tag); el.textContent = text; parent.append(el); return el;
}
function control(parent, title, choices) {
  const el = node(node(parent, 'label', title), choices ? 'select' : 'input');
  if (choices) for (const item of choices) node(el, 'option', item).value = item;
  return el;
}
const read = Object.entries(roles).map(([role, description]) => {
  const line = node(get('roles'), 'section'); line.className = 'desk';
  node(line, 'h3', role); node(line, 'p', description);
  const row = node(line, 'div'); row.className = 'nb-row';
  const provider = control(row, 'Provider', ['llama','openai']);
  const model = control(row, 'Model ID (without provider)');
  model.placeholder = 'Not configured here'; model.maxLength = 180;
  const details = node(line, 'details'); node(details, 'summary', 'Optional settings');
  const fields = node(details, 'div'); fields.className = 'nb-row';
  const inputs = {};
  for (const [key,[min,max]] of Object.entries(limits)) {
    if (role === 'embedding' && !['context','timeout'].includes(key)) continue;
    const el = control(fields, key === 'timeout' ? 'timeout (seconds)' : key);
    Object.assign(el,{type:'number',min,max,step:['temperature','top_p','timeout'].includes(key)?'any':'1'});
    inputs[key] = el;
  }
  if (role !== 'embedding') {
    inputs.revision = control(fields, 'Backend revision');
    inputs.reasoning_effort = control(fields,'Reasoning effort',['','none','minimal','low','medium','high','xhigh']);
  }
  function update() {
    for (const key of ['seed','top_k','reasoning_effort']) if (inputs[key]) {
      const hidden = (key === 'reasoning_effort') !== (provider.value === 'openai');
      inputs[key].parentElement.hidden = hidden; inputs[key].disabled = hidden;
    }
  }
  provider.onchange = update; update();
  return (folder, origin) => {
    const options = {};
    for (const [key,el] of Object.entries(inputs)) if (!el.disabled && el.value !== '')
      options[key] = el.type === 'number' ? el.valueAsNumber : el.value;
    const id = model.value.trim();
    if (!id && !Object.keys(options).length) return '';
    if (!/^[a-zA-Z0-9_][a-zA-Z0-9_./:+-]{0,179}$/.test(id) || id.includes('//') || id.endsWith('/') ||
        (options.revision && !/^[A-Za-z0-9_.:-]{1,80}$/.test(options.revision)) || options.top_p === 0 ||
        (role !== 'embedding' && (options.tokens ?? (provider.value === 'openai' ? 2048 : 1024)) + 256 >= (options.context ?? 16384))) {
      details.open = true; throw Error(`Check ${role}: model ID, revision, top_p and room for input.`);
    }
    const pinned = provider.value === 'llama' && origin !== 'http://pilot-model:8080';
    const args = Object.entries(options).map(([key, value]) => {
      if (typeof value === 'number' && !/^[0-9]+(?:\.[0-9]{1,6})?$/.test(String(value)))
        throw Error(`Use at most six decimal places for ${role} ${key}.`);
      return ` '${key}=${value}'`;
    }).join('');
    return `bash set-model.sh '${folder}' ${role} '${provider.value}/${id}'${args}${pinned ? ` 'origin=${origin}'` : ''}`;
  };
});
const clear = () => { get('commands').value = ''; get('result').hidden = true; get('status').textContent = ''; };
get('plan').oninput = clear;
get('plan').onsubmit = event => {
  event.preventDefault(); clear();
  const folder = get('folder').value, origin = get('origin').value;
  try {
    if (!/^\/[a-zA-Z0-9_./-]+$/.test(folder) || folder.split('/').includes('..') ||
        !/^https?:\/\/[a-z0-9.-]+(?::[1-9][0-9]{0,4})?$/.test(origin) || new URL(origin).hostname === 'api.openai.com')
      throw Error('Check the absolute key directory and local service origin.');
    const commands = read.map(fn => fn(folder, origin)).filter(Boolean);
    if (!commands.length) throw Error('Enter at least one model ID.');
    get('commands').value = commands.join('\n'); get('result').hidden = false;
    get('status').textContent = `${commands.length} of 10 bindings in this plan. ` +
      (commands.some(line => line.includes("'openai/")) ? 'External processing: review destinations, spend and outbound overlay before enabling. ' : '') +
      `Set PILOT_LLAMA_ORIGIN=${origin} for local roles.`;
  } catch (error) { get('status').textContent = error.message; }
};
