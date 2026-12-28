'use strict';
const $ = id => document.getElementById(id);
const label = key => key[0].toUpperCase() + key.slice(1).replaceAll('_', ' ');
const date = t => new Date(t).toLocaleString();
const title = c => c.kind === 'soul' ? c.observer : c.observer + ' → ' + c.subject;
const evidence = grant => data.sources.find(s => s.grant_id === grant)?.evidence;
const reading = id => data.runs.find(r => r.id === id);
const notice = text => { $('notice').textContent = text; };
let data, selected, generation = 0;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function action(text, fn, cls = 'secondary') {
  const b = el('button', text, cls);
  b.onclick = () => fn(b);
  return b;
}
function group(...children) {
  const row = el('div', '', 'actions');
  row.append(...children);
  return row;
}
async function api(path = '', body) {
  const response = await fetch('/api/v1/cards' + path, body === undefined ? {} : {
    method: 'POST', headers: {'X-Observatory': '1', 'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail);
  return result;
}
async function refresh(force = false) {
  const request = ++generation;
  try {
    const next = await api();
    if (request !== generation || (!force && JSON.stringify(data) === JSON.stringify(next))) return;
    if ($('edit').open && data && JSON.stringify(data.cards) !== JSON.stringify(next.cards)) {
      $('edit').close();
      notice('Card data changed. Check current entries before editing again.');
    }
    data = next;
    selected ??= data.cards[0]?.id;
    render();
  } catch (err) {
    notice('Refresh failed: ' + err.message);
  }
}
async function change(path, body = {}, open = false) {
  notice(path.endsWith('/interpret') || path.endsWith('/route') ? 'Reading evidence…' : 'Saving…');
  try {
    const result = await api(path, body);
    if (open) {
      selected = result.id;
      $('search').value = $('filter').value = '';
    }
    notice(({pending: 'Suggestion ready for review.', skipped: 'No supported interpretation.',
      human: 'Needs human review. No proposal generated.', failed: 'Interpretation failed. See Activity.'})[result?.state] || 'Saved.');
  } catch (err) {
    notice(err.message);
  }
  await refresh(true);
}
function select(id) {
  selected = id;
  render();
  if (window.innerWidth <= 700) $('card').scrollIntoView();
}
function list() {
  const nav = $('library');
  nav.replaceChildren();
  for (const c of data.cards) {
    if ($('filter').value && $('filter').value !== c.kind) continue;
    if (!title(c).toLowerCase().includes($('search').value.trim().toLowerCase())) continue;
    const b = action('', () => select(c.id), '');
    b.setAttribute('aria-current', String(c.id === selected));
    b.append(el('small', label(c.kind), c.kind), el('span', title(c)));
    nav.append(b);
  }
  if (!nav.childElementCount) nav.append(el('small', 'No matching cards'));
}
function rolesText(plan) {
  const name = r => r.model + ' at ' + (plan.origins[r.provider] || r.provider + ' (unavailable)');
  return 'Router: ' + name(plan.roles.router) + '\nOn escalation: ' + name(plan.roles.interpreter);
}
function trace(r) {
  if (!r.router) return r.model;
  return r.router + (r.route ? ' · ' + label(r.route) : '') + (r.route === 'escalate' ? ' → ' + r.model : '');
}
function monitor() {
  const count = state => data.runs.filter(r => r.state === state).length;
  $('counts').textContent = count('running') + ' running · ' + (count('pending') + count('human')) + ' for review';
  const plan = data.pipeline;
  $('pipeline').textContent = (plan.roles ? rolesText(plan) : 'Two tiers · offline examples') +
    (plan.blocked ? '\n' + plan.blocked : '');
  $('model').textContent = data.profile ? 'Direct: ' + data.profile.model + ' · ' + data.profile.url :
    'Direct: ' + data.blocked;
  $('runs').replaceChildren();
  for (const r of data.runs) {
    const c = data.cards.find(card => card.id === r.card);
    const b = action('', () => select(c.id), '');
    b.append(el('strong', '#' + r.id + ' · ' + label(r.state), r.state),
      el('span', label(c.kind) + ' · ' + title(c)), el('small', trace(r) + ' · ' + date(r.started)));
    if (r.error) b.append(el('small', r.error));
    $('runs').append(b);
  }
  if (!data.runs.length) $('runs').append(el('small', 'Interpretations will appear here.'));
}
function editor(c, field, r) {
  const fields = $('field');
  fields.replaceChildren(...data.fields[c.kind].map(k => new Option(label(k), k)));
  fields.disabled = !!field;
  fields.value = field || data.fields[c.kind].find(k => !c.entries[k]) || fields.value;
  $('editTitle').textContent = (r ? 'Review suggestion' : 'Edit card') + ' · ' + title(c);
  $('context').textContent = r ? 'Evidence: ' + evidence(r.grant_id) + ' · ' + r.reason : '';
  const update = () => {
    const current = c.entries[fields.value]?.value;
    $('previous').textContent = 'Current: ' + (current || 'Not set');
    $('value').value = r?.value || current || '';
  };
  fields.onchange = update;
  update();
  $('save').textContent = r ? 'Approve value' : 'Save change';
  $('editor').onsubmit = event => {
    event.preventDefault();
    const key = fields.value;
    if (!$('value').value.trim()) return;
    $('edit').close();
    change('/' + c.id + '/edit', {field:key, value:$('value').value.trim(),
      previous:c.versions[key] || 0, proposal:r?.id});
  };
  $('edit').showModal();
}
function proposal(c, r) {
  const row = el('div', '', 'proposal');
  if (r.state === 'human') {
    row.append(el('strong', 'Human review #' + r.id), el('p', evidence(r.grant_id)),
      el('small', 'No proposed value. Review the source here; withdraw it if inappropriate.'),
      group(action('Dismiss flag', () => change('/' + c.id + '/dismiss/' + r.id))));
    return row;
  }
  row.append(el('strong', 'Review #' + r.id + ' · ' + label(r.field) + ' · ' + r.basis),
    el('p', r.value), el('small', 'Current: ' + (c.entries[r.field]?.value || 'Not set')),
    el('p', '“' + evidence(r.grant_id) + '”'), el('small', trace(r) + ': ' + r.reason),
    group(action('Review or revise', () => editor(c, r.field, r), ''),
      action('Dismiss', () => change('/' + c.id + '/dismiss/' + r.id))));
  return row;
}
function sources(c, pane) {
  const soul = c.kind === 'soul';
  const base = '/' + c.id;
  pane.append(el('h3', 'Evidence'), el('small', soul ?
    'Self reports only. Suggestions never become an agent’s own words.' :
    'Direct reports from this subject. Person and relationship cards share this direction’s evidence.'));
  for (const s of data.sources.filter(s => s.observer === c.observer && s.subject === c.subject)) {
    const row = el('div', '', 'piece');
    const run = revision => change(base + '/interpret', {grant:s.grant_id, revision});
    const plan = data.pipeline;
    const route = revision => change(base + '/route', {grant:s.grant_id, revision});
    const tiers = action('Route evidence', () => {
      if (confirm('Send this invented observation for ' + c.kind + ' review? Up to two calls. ' +
          'Cloud fees may apply.\n\n' + rolesText(plan) + '\n\n' + s.evidence)) route(plan.revision);
    }, '');
    tiers.disabled = !!plan.blocked;
    const model = action('Ask directly', () => {
      const p = data.profile;
      if (confirm('Send this invented observation to ' + p.model + ' at ' + p.url +
          ' for a ' + c.kind + ' proposal?\n\n' + s.evidence)) run(p.revision);
    }, '');
    model.disabled = !data.profile;
    row.append(el('small', 'Record · ' + s.id), el('p', s.evidence),
      group(action('Run example rules', () => route(null)), tiers, model,
        action('Withdraw', () => {
          if (confirm('Remove this source and hide dependent readings and edits across this perspective? The retained record stays.'))
            change(base + '/withdraw/' + s.grant_id);
        })));
    pane.append(row);
  }
  const details = el('details');
  details.append(el('summary', 'Assign a retained observation'));
  const available = data.sources.filter(s => !s.grant_id && s.origin === (soul ? 'self' : 'user'));
  if (!available.length) details.append(el('p', 'No unassigned eligible records. Use Try example or submit synthetic evidence in Inbox.'));
  for (const s of available) {
    const row = el('div', '', 'piece');
    row.append(el('small', s.origin + ' · ' + s.id), el('p', s.evidence), action('Assign', () => {
      if (confirm('Confirm the speaker and observer for ' + title(c) + '. Invented data only.'))
        change(base + '/bind/' + s.id);
    }));
    details.append(row);
  }
  pane.append(details);
}
function render() {
  list();
  monitor();
  const pane = $('card');
  const c = data.cards.find(item => item.id === selected);
  pane.replaceChildren();
  if (!c) {
    pane.append(el('h2', 'Start with a perspective'),
      el('p', 'Create a Soul Card for an invented agent, or try three linked cards with sample evidence. No model needed.'));
    return;
  }
  pane.append(el('p', label(c.kind) + ' card', 'eyebrow ' + c.kind), el('h2', title(c)),
    el('p', {soul:'Identity, experience and aspirations',person:'What the observer understands about the subject',
      relationship:'How the observer sees their connection'}[c.kind], 'hint'));
  for (const r of data.runs.filter(r => r.card === c.id && ['pending', 'human'].includes(r.state))) pane.append(proposal(c, r));
  const heading = el('div', '', 'bar');
  heading.append(el('strong', 'Current entries'), action('+ Add field', () => editor(c)));
  pane.append(heading);
  for (const [field, item] of Object.entries(c.entries)) {
    const row = el('div', '', 'piece');
    const r = reading(item.reading);
    row.append(el('strong', label(field)), el('p', item.value),
      el('small', label(item.author) + ' · ' + date(item.created)));
    if (r) row.append(el('small', 'From #' + r.id + ' · original proposal: ' + r.basis + ' · ' + evidence(r.grant_id)));
    row.append(group(action('Edit', () => editor(c, field)), action('Clear', () => {
      if (confirm('Clear this entry? History is retained.'))
        change('/' + c.id + '/edit', {field, value:null, previous:item.id});
    })));
    pane.append(row);
  }
  if (!Object.keys(c.entries).length) pane.append(el('small', 'No approved entries yet.'));
  sources(c, pane);
  const history = el('details');
  history.append(el('summary', 'Change history · ' + c.history.length));
  for (const h of c.history) {
    history.append(el('p', label(h.field) + ': ' + (h.value || 'Cleared')),
      el('small', h.author + ' · ' + date(h.created) + (h.reading ? ' · proposal #' + h.reading : '')));
  }
  pane.append(history);
  const log = el('details');
  log.append(el('summary', 'Interpretation history'));
  for (const r of data.runs.filter(r => r.card === c.id)) {
    log.append(el('p', '#' + r.id + ' · ' + r.state + ' · ' + trace(r) + ' · ' + date(r.started)),
      el('small', r.error || (r.field ? label(r.field) + ' · ' + r.basis + ': ' + r.value + ' — ' + r.reason : r.state)));
  }
  pane.append(log);
}
$('configure').onclick = () => {
  if (!data) return;
  const {roles, origins, revision} = data.pipeline;
  const read = key => ({provider:$(key + 'Provider').value, model:$(key + 'Model').value.trim()});
  for (const key of ['router', 'interpreter']) {
    $(key + 'Provider').value = roles?.[key].provider || 'llama';
    $(key + 'Model').value = roles?.[key].model || '';
  }
  $('destinations').textContent = 'llama.cpp: ' + (origins.llama || 'set LLAMA_ORIGIN') +
    ' · OpenAI: ' + (origins.openai || 'disabled or missing key');
  const save = pair => {
    $('models').close();
    change('/models', {revision, roles:pair});
  };
  $('roles').onsubmit = event => {
    event.preventDefault();
    save({router:read('router'), interpreter:read('interpreter')});
  };
  $('disable').onclick = () => save(null);
  $('models').showModal();
};
$('add').onclick = () => $('create').showModal();
$('demo').onclick = () => {
  if (confirm('Create three cards and three retained synthetic records in this sandbox? No model calls.'))
    change('/demo', {}, true);
};
$('type').onchange = () => {
  $('other').hidden = $('subject').disabled = $('type').value === 'soul';
  $('subject').required = !$('other').hidden;
};
$('type').onchange();
$('newForm').onsubmit = event => {
  event.preventDefault();
  const kind = $('type').value, observer = $('observer').value;
  $('create').close();
  change('', {kind, observer, subject:kind === 'soul' ? observer : $('subject').value}, true);
};
for (const b of document.querySelectorAll('.cancel')) b.onclick = () => b.closest('dialog').close();
$('filter').onchange = $('search').oninput = () => { if (data) list(); };
$('reload').onclick = () => { notice(''); refresh(true); };
notice('');
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 4000);
