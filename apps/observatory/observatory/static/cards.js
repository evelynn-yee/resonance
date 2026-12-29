'use strict';
const $ = id => document.getElementById(id);
const label = key => key[0].toUpperCase() + key.slice(1).replaceAll('_', ' ');
const date = t => new Date(t).toLocaleString();
const scoped = location.pathname === '/spaces';
const sid = new URLSearchParams(location.search).get('id');
const directory = '/api/v1/spaces';
const identity = id => data.identities?.find(i => i.subject === id);
function display(id) {
  const name = identity(id)?.label;
  return name && id !== name ? name + ' (' + id + ')' : id;
}
const title = c => c.kind === 'soul' ? display(c.observer) : display(c.observer) + ' → ' + display(c.subject);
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
  const base = scoped ? directory + '/' + sid + '/cards' : '/api/v1/cards';
  return request(base + path, body);
}
async function request(url, body) {
  const response = await fetch(url, body === undefined ? {} : {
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
    if ($('edit').open && data && (JSON.stringify(data.cards) !== JSON.stringify(next.cards) ||
        JSON.stringify(data.runs) !== JSON.stringify(next.runs))) {
      $('edit').close();
      notice('Card data changed. Check current entries before editing again.');
    }
    if ($('reply').open && data && JSON.stringify(data.cards) !== JSON.stringify(next.cards)) $('reply').close();
    data = next;
    selected ??= data.cards[0]?.id;
    render();
  } catch (err) {
    notice('Refresh failed: ' + err.message);
  }
}
async function change(path, body = {}, open = false) {
  notice(path.endsWith('/understand') ? 'Looking for a shared theme…' : path.endsWith('/interpret') || path.endsWith('/route') ? 'Reading evidence…' : 'Saving…');
  try {
    const result = await api(path, body);
    if (open) {
      selected = result.id;
      $('search').value = $('filter').value = '';
    }
    notice(({compare: 'Comparison ready. Check the two readings.', accepted: 'Added to the card.', pending: 'Suggestion ready for review.', skipped: 'No supported interpretation.',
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
    const terms = [title(c), ...(identity(c.subject)?.aliases || [])].join(' ');
    if (!terms.toLowerCase().includes($('search').value.trim().toLowerCase())) continue;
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
function current(c, field) {
  return c.timeline[field]?.current.map(group => group.value).join(' · ') || 'Not set';
}
function editor(c, field, r, fact) {
  const fields = $('field');
  fields.replaceChildren(...data.fields[c.kind].map(k => new Option(label(k), k)));
  fields.disabled = !!field;
  fields.value = field || data.fields[c.kind].find(k => !c.timeline[k]) || fields.value;
  $('editTitle').textContent = (r ? 'Review suggestion' : fact ? 'Edit fact' : 'Add fact') + ' · ' + title(c);
  $('context').textContent = r ? 'Evidence: ' + evidence(r.grant_id) + ' · ' + r.reason : '';
  const update = () => {
    $('previous').textContent = 'Current: ' + current(c, fields.value);
    $('value').value = r?.value || fact?.value || '';
    $('since').value = fact?.valid_from || '';
    $('until').value = fact?.valid_until || '';
    $('markRow').hidden = !c.lenses;
    $('mark').checked = !!fact?.turning_point;
    $('disputed').checked = fact?.disputed || false;
    $('until').min = $('since').value;
  };
  fields.onchange = update;
  $('since').oninput = () => { $('until').min = $('since').value; };
  update();
  $('save').textContent = r ? 'Approve value' : 'Save change';
  $('editor').onsubmit = event => {
    event.preventDefault();
    const key = fields.value;
    if (!$('value').value.trim()) return;
    $('edit').close();
    change('/' + c.id + '/edit', {field:key, value:$('value').value.trim(),
      fact:fact?.fact ?? null, valid_from:$('since').value || null,
      valid_until:$('until').value || null, disputed:$('disputed').checked,
      turning_point:!!c.lenses && $('mark').checked, previous:c.versions[key] || 0, proposal:r?.id});
  };
  $('edit').showModal();
}
function proposal(c, r) {
  const row = el('div', '', 'proposal');
  row.id = 'report-' + r.id;
  if (r.state === 'human') {
    row.append(el('strong', 'Human review #' + r.id), el('p', evidence(r.grant_id)),
      el('small', 'No proposed value. Review the source here; withdraw it if inappropriate.'),
      group(action('Dismiss flag', () => change('/' + c.id + '/dismiss/' + r.id))));
    return row;
  }
  row.append(el('strong', 'Review #' + r.id + ' · ' + label(r.field) + ' · ' + r.basis),
    el('p', r.value), el('small', 'Current: ' + current(c, r.field)),
    el('p', '“' + evidence(r.grant_id) + '”'), el('small', trace(r) + ': ' + r.reason),
    group(action('Review or revise', () => editor(c, r.field, r), ''),
      action('Dismiss', () => change('/' + c.id + '/dismiss/' + r.id))));
  return row;
}
function sources(c, pane) {
  const soul = c.kind === 'soul';
  const base = '/' + c.id;
  pane.append(el('h3', 'Evidence'), el('small', scoped ? speaker(c) : soul ?
    'Self reports only. Suggestions never become an agent’s own words.' :
    'Direct reports from this subject. Person and relationship cards share this direction’s evidence.'));
  for (const s of data.sources.filter(s => s.observer === c.observer && s.subject === c.subject && (!scoped || s.destination === c.id))) {
    const row = el('div', '', 'piece');
    const run = revision => change(base + '/interpret', {grant:s.grant_id, revision});
    const plan = data.pipeline;
    const route = revision => change(base + '/route', {grant:s.grant_id, revision, automatic:scoped});
    const tiers = action('Route evidence', () => {
      if (confirm('Send this observation for ' + c.kind + ' review? In spaces, full quotes and tentative interpretations can be added automatically. Up to two calls. ' +
          'Cloud fees may apply.\n\n' + rolesText(plan) + '\n\n' + s.evidence)) route(plan.revision);
    }, '');
    tiers.disabled = !!plan.blocked;
    const model = action('Ask directly', () => {
      const p = data.profile;
      if (confirm('Send this observation to ' + p.model + ' at ' + p.url +
          ' for a ' + c.kind + ' proposal?\n\n' + s.evidence)) run(p.revision);
    }, '');
    model.disabled = !data.profile;
    if (scoped) model.hidden = true;
    row.append(el('small', label(s.scope) + ' · ' + (scoped ? 'Experienced ' + s.experienced : 'Record · ' + s.id)), el('p', s.evidence),
      group(...(scoped ? [] : [action('Run example rules', () => route(null)), model]), tiers,
        action('Withdraw', () => {
          if (confirm('Remove this source and hide dependent readings and edits across this perspective? The retained record stays.'))
            change(base + '/withdraw/' + s.grant_id);
        })));
    pane.append(row);
  }
  if (scoped) return;
  const details = el('details');
  details.append(el('summary', 'Assign a retained observation'));
  const available = data.sources.filter(s => !s.grant_id && s.origin === (soul ? 'self' : 'user'));
  if (!available.length) details.append(el('p', 'No unassigned eligible records. Use Try example or submit evidence in Inbox.'));
  for (const s of available) {
    const row = el('div', '', 'piece');
    row.append(el('small', s.origin + ' · ' + s.id), el('p', s.evidence), action('Assign', () => {
      if (confirm('Confirm the speaker and observer for ' + title(c) + '. Check the selected source.'))
        change(base + '/bind/' + s.id);
    }));
    details.append(row);
  }
  pane.append(details);
}
function period(f) {
  const start = f.valid_from ? 'From ' + f.valid_from : 'Start unknown';
  return start + (f.valid_until ? ' through ' + f.valid_until : '') + (f.disputed ? ' · disputed' : '');
}
function factGroup(c, field, item) {
  const block = el('div', '', 'fact');
  block.id = 'fact-' + item.facts[0].id;
  block.append(el('strong', item.value));
  for (const f of item.facts) {
    const r = reading(f.reading);
    const line = el('div', '', 'support');
    line.id = 'support-' + f.id;
    if (f.turning_point) line.append(el('strong', 'Possible turning point'));
    line.append(el('small', period(f) + ' · recorded ' + f.recorded.slice(0, 10) + ' · ' + label(f.author)));
    if (r) line.append(el('small', (f.experienced ? 'Experienced ' + f.experienced + ' · ' : '') + 'Source #' + r.id + ' · original proposal: ' + r.basis + ' · ' + evidence(r.grant_id)));
    line.append(group(action('Edit', () => editor(c, field, null, f)), action('Clear', () => {
      if (confirm('Clear only this fact? Its edit history stays. Use an end date for a past fact.'))
        change('/' + c.id + '/edit', {field, fact:f.fact, value:null, previous:c.versions[field]});
    })));
    block.append(line);
  }
  return block;
}
function understanding(c, field, view) {
  const info = view.understanding;
  const box = el('div', '', 'understanding');
  box.append(el('strong', 'Understanding'), el('small', 'An interpretation, not a fact.'));
  const lens = !!c.lenses?.[field];
  const facts = view.current.filter(g => !g.tentative);
  const path = '/' + c.id + '/understand';
  for (const draft of [info.approved, info.pending]) {
    if (!draft) continue;
    const pending = draft.state === 'pending';
    const panel = el('div', '', draft.state);
    if (lens && c.kind === 'soul') panel.append(el('strong', 'Owner only · self-reflection'));
    else if (lens) panel.append(el('strong', pending ? 'Proposed reply context' : 'Visible to the reader'));
    panel.append(el('small', (pending ? 'For review' : 'Approved') + ' · ' + draft.model +
      ' · ' + date(draft.reviewed || draft.created)), el('p', draft.hypothesis),
      el('small', 'Why: ' + draft.reason));
    if (lens && pending) panel.append(el('small',
      'Check the sentence itself against the dates below. Is anything exaggerated, understated or reversed? The explanation stays private.'));
    const links = el('ul');
    for (const ids of draft.citations) {
      const fact = facts.find(g => g.facts[0].id === ids[0]);
      const a = el('a', (lens ? label(fact.field) + ' · ' + fact.experienced + ' · ' : '') + fact.value);
      a.href = (lens ? '#support-' : '#fact-') + ids[0];
      const li = el('li');
      li.append(a);
      links.append(li);
    }
    const review = action => change(path + '/' + draft.id, {action});
    panel.append(links, pending ? group(
      action(info.approved ? 'Replace understanding' : 'Approve understanding', () => review('approve'), ''),
      action('Dismiss draft', () => review('dismiss'))) :
      group(action('Retire understanding', () => review('retire'))));
    box.append(panel);
  }
  if (!info.pending) {
    const plan = data.pipeline;
    const run = revision => change(path, {field, context:info.context, revision});
    const ask = action('Suggest understanding', () => {
      const model = plan.roles.interpreter;
      const values = facts.map((g, i) => (i+1) + '. ' + (lens ? g.field + ' · ' + g.experienced + (g.turning_point ? ' · marked · ' : ' · ') : '') + g.value).join('\n');
      if (confirm('Send these ' + c.kind + ' facts for ' + label(field) + ' to ' +
          model.model + ' at ' + plan.origins[model.provider] +
          '? One interpreter call. Cloud fees may apply.\n\n' + values)) run(plan.revision);
    });
    ask.disabled = !!plan.blocked;
    if (plan.blocked) box.append(el('small', plan.blocked));
    const buttons = group(ask);
    if (lens || c.kind === 'soul' && field === 'identity' && facts.length === 2 &&
        ['A lighthouse keeper', 'Chart maker'].every(v => facts.some(g => g.value === v)))
      buttons.append(action('Try offline synthesis', () => run(null)));
    box.append(buttons);
  }
  return box;
}
function timeline(c, field, view) {
  const row = el('section', '', 'piece timeline');
  row.id = 'field-' + field;
  const header = el('div', '', 'bar');
  header.append(el('strong', label(field)), scoped ? action('+ Memory', () => memory(c, field)) : action('+ Add fact', () => editor(c, field)));
  row.append(header, el('p', view.summary, 'preview'));
  if (view.understanding) row.append(understanding(c, field, view));
  else if (view.current.length >= 2) row.append(el('small',
    'Understanding needs 2–8 distinct non-tentative facts, separate sources and no open disputes.'));
  if (view.conflict) row.append(el('p', 'Competing names. Review dates or mark the disputed entry.', 'warning'));
  for (const item of view.current) row.append(factGroup(c, field, item));
  for (const state of ['disputed', 'upcoming', 'past']) {
    if (!view[state].length) continue;
    const details = el('details');
    details.open = state === 'disputed';
    details.append(el('summary', label(state) + ' · ' + view[state].length));
    for (const item of view[state]) details.append(factGroup(c, field, item));
    row.append(details);
  }
  return row;
}
let echoRequest = 0;
async function showEchoes() {
  const requestId = ++echoRequest;
  const dialog = $('rejectionDialog'), list = $('echoList'), find = $('echoSearch');
  if (!dialog.open) { find.value = ''; dialog.showModal(); }
  list.replaceChildren();
  $('echoCount').textContent = 'Loading…';
  $('clearEchoes').disabled = true;
  find.oninput = null;
  try {
    await refresh(true);
    const {groups,limit} = await api('/rejections');
    if (!dialog.open || requestId !== echoRequest) return;
    function filter() {
      list.replaceChildren();
      for (const item of groups) {
        const card = data.cards.find(c => c.id === item.card);
        if (!card) continue;
        const heading = title(card) + ' · ' + label(card.kind) + ' · ' + label(item.field);
        const origins = Object.entries(item.origins).map(([name,n]) => label(name) + ' × ' + n).join(' · ');
        if (![heading,item.value,origins,item.scope].join(' ').toLowerCase().includes(find.value.trim().toLowerCase())) continue;
        const box = el('section', '', 'piece');
        box.append(el('strong', item.value), el('p', heading),
          el('small', item.events + ' distinct event' + (item.events === 1 ? '' : 's') + ' · ' + origins + ' · ' + item.scope + ' · ' + date(item.last)),
          el('p', 'Exact matches: ' + item.exact + ' · Direct reports in field: ' + item.direct, item.exact ? '' : 'warning'));
        const reports = el('details');
        reports.append(el('summary', 'Compare original reports'));
        for (const value of item.originals) reports.append(el('p', value));
        if (item.direct > item.originals.length) reports.append(el('small','Open the card for more reports.'));
        if (item.direct) box.append(reports);
        box.append(action('Open card', () => { dialog.close(); select(item.card); $('card').scrollIntoView(); }));
        list.append(box);
      }
      $('echoCount').textContent = (groups.length ? list.childElementCount + ' of ' + groups.length + ' claims' : 'No rejected echoes yet') +
        ' · Latest ' + limit + ' derived submissions in this space. Repetition never counts as support.';
    }
    find.oninput = filter;
    filter();
    $('clearEchoes').disabled = !groups.length;
  } catch (err) { if (requestId === echoRequest) $('echoCount').textContent = err.message; }
}
$('rejections').onclick = $('reloadEchoes').onclick = showEchoes;
$('closeEchoes').onclick = () => $('rejectionDialog').close();
$('rejectionDialog').onclose = () => { ++echoRequest; $('echoList').replaceChildren(); $('echoSearch').oninput = null; };
$('clearEchoes').onclick = async () => {
  if (!confirm('Clear rejected echoes for this space? Cards and original evidence are unchanged.')) return;
  try { await api('/rejections/clear', {}); if ($('rejectionDialog').open) await showEchoes(); }
  catch (err) { $('echoCount').textContent = err.message; }
};
function inbox() {
  if (!scoped) return;
  $('rejections').hidden = false;
  $('inbox').hidden = false;
  $('inbox').querySelector('summary').textContent = 'Reflection queue · ' + data.reflection.length;
  const steps = $('steps');
  steps.replaceChildren(el('small', 'Review experiences first. Reflections are optional and never become evidence.'));
  const stages = {reconsider:'Reconsider', experience:'Review report', review:'Review draft', personal:'Reflect on field',
    relationship:'Reflect on relationship'};
  for (const task of data.reflection) {
    const card = data.cards.find(c => c.id === task.card);
    const where = task.prior ? 'prior-' + task.prior : task.reading ? 'report-' + task.reading :
      (card.lenses?.[task.field] ? 'lens-' : 'field-') + task.field;
    const text = stages[task.stage] + ' · ' + title(card) + ' · ' +
      (task.reading ? '#' + task.reading : label(task.field));
    steps.append(action(text, () => {
      select(card.id);
      const target = $(where);
      if (task.prior) target.open = true;
      target.tabIndex = -1;
      target.focus({preventScroll:true});
      target.scrollIntoView({block:'center'});
    }));
  }
}
function blindReview(c, item) {
  const box = el('details', '', 'piece');
  box.id = 'prior-' + item.prior;
  const result = item.comparison;
  const title = result ? 'Compare · ' + label(result.verdict) : 'Reconsider · ' + label(item.reason);
  box.append(el('summary', title + ' · ' + label(item.field)),
    el('p', 'Earlier interpretation: ' + item.hypothesis),
    el('small', 'Only original reports enter the first request. The second compares the two readings. Neither is new evidence.'));
  const path = '/' + c.id + '/reconsider/' + item.prior;
  const body = {snapshot:item.snapshot};
  const inputs = JSON.stringify(item.evidence, null, 2);
  if (result) {
    box.open = true;
    box.append(el('p', 'Fresh reading: ' + result.reading), el('small', 'Cites: ' + result.citations.join(', ')),
      el('p', result.reason, result.verdict === 'consistent' ? '' : 'warning'),
      el('small', 'Keeping closes this comparison. It cannot restore an expired or superseded reading.'),
      group(...['keep','retire'].map(choice => action(label(choice) + ' prior', () =>
        change(path + '/resolve', {...body, action:choice})))));
  } else {
    const plan = data.pipeline;
    const run = action('Blind second opinion', () => {
      const model = plan.roles.interpreter;
      if (confirm('Two calls to ' + model.model + ' at ' + plan.origins[model.provider] +
          '. Cloud fees may apply. First send these reports; then send the earlier interpretation and fresh reading.\n\n' +
          inputs + '\n\nEarlier interpretation: ' + item.hypothesis)) change(path, {...body, revision:plan.revision});
    });
    run.disabled = !!plan.blocked || item.blocked;
    box.append(run);
    if (run.disabled) box.append(el('small', item.blocked ? 'Too much evidence for a complete review.' : plan.blocked));
  }
  for (const entry of item.evidence.reports) for (const o of entry.observations)
    box.append(el('p', '#' + entry.number + ' · ' + o.experienced + ' · ' + o.status + ' · ' + o.stimulus + ': ' + o.value));
  return box;
}
function render() {
  inbox();
  list();
  monitor();
  const pane = $('card');
  const c = data.cards.find(item => item.id === selected);
  pane.replaceChildren();
  if (!c) {
    pane.append(el('h2', 'Start with a perspective'),
      el('p', 'Create a Soul Card for an agent, or try three linked cards with sample evidence. No model needed.'));
    return;
  }
  pane.append(el('p', label(c.kind) + ' card', 'eyebrow ' + c.kind), el('h2', title(c)),
    el('p', {soul:'Identity, experience and aspirations',person:'What the observer understands about the subject',
      relationship:'How the observer sees their connection'}[c.kind], 'hint'));
  if (scoped) {
    pane.append(group(action('Edit identity', () => editIdentity(identity(c.subject))),
      action('External identities', () => externalIdentities(c.subject))));
    perspectives(c, pane);
    for (const item of data.reconsider.filter(r => r.card === c.id)) pane.append(blindReview(c, item));
    if (c.lenses) lenses(c, pane);
  }
  for (const r of data.runs.filter(r => r.card === c.id && ['pending', 'human'].includes(r.state))) pane.append(proposal(c, r));
  const heading = el('div', '', 'bar');
  heading.append(el('strong', 'Facts · ' + data.today + ' UTC'), scoped ? action('+ Add memory', () => memory(c)) : action('+ Add field', () => editor(c)));
  pane.append(heading);
  for (const field of data.fields[c.kind]) {
    if (c.timeline[field]) pane.append(timeline(c, field, c.timeline[field]));
  }
  if (!Object.keys(c.timeline).length) pane.append(el('small', 'No approved entries yet.'));
  sources(c, pane);
  const history = el('details');
  history.append(el('summary', 'Change history · ' + c.history.length));
  for (const h of c.history) {
    history.append(el('p', label(h.field) + ': ' + (h.value || 'Cleared')),
      el('small', period(h) + ' · ' + h.author + ' · ' + date(h.created) + (h.reading ? ' · proposal #' + h.reading : '')));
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
function speaker(c) {
  return {soul:'Agent’s own self-report', person:'What the person told this agent',
    relationship:'How the agent describes its own experience with this person'}[c.kind];
}
function memory(c, field) {
  $('memoryTitle').textContent = 'New memory · ' + title(c);
  $('speaker').textContent = speaker(c);
  $('dimension').replaceChildren(...data.fields[c.kind].map(k => new Option(label(k), k)));
  if (field) $('dimension').value = field;
  $('experienced').value = $('experienced').max = data.today;
  $('report').value = '';
  $('reviewReport').checked = false;
  $('stimulus').value = 'unknown';
  $('memoryForm').onsubmit = event => {
    event.preventDefault();
    $('memoryDialog').close();
    change('/' + c.id + '/memory', {scope:$('memoryScope').value, field:$('dimension').value, review:$('reviewReport').checked, stimulus:$('stimulus').value,
      experienced:$('experienced').value, text:$('report').value});
  };
  $('memoryDialog').showModal();
}
function editIdentity(person) {
  $('identityTitle').textContent = person ? 'Edit identity' : 'Add a person · ' + data.agent;
  $('localId').disabled = !!person;
  $('localId').value = person?.subject || '';
  $('display').value = person?.label || '';
  $('aliases').value = person?.aliases.join(', ') || '';
  $('identityForm').onsubmit = event => {
    event.preventDefault();
    $('identityDialog').close();
    change('/identities', {subject:$('localId').value, label:$('display').value,
      aliases:$('aliases').value.split(',').map(v => v.trim()).filter(Boolean),
      previous:person?.version || 0}, !person);
  };
  $('identityDialog').showModal();
}
function externalIdentities(subject) {
  const dialog = $('linksDialog'), form = $('linksForm'), list = $('linksList');
  const self = subject === data.agent;
  form.reset();
  $('linkKind').value = self ? 'agent' : 'human';
  $('linkKind').disabled = self;
  $('linksTitle').textContent = 'External identities · ' + display(subject);
  $('linksHelp').textContent = self ? 'These responding agent accounts select this space.' :
    `These accounts identify this contact only in ${display(data.agent)}’s space. Linking does not copy memories.`;
  list.replaceChildren();
  let closed = false, busy = false;
  dialog.onclose = () => { closed = true; list.replaceChildren(); form.reset(); };
  async function update(path, body) {
    if (busy || closed) return;
    busy = true;
    $('linkSave').disabled = true;
    $('linksStatus').textContent = body ? 'Saving…' : 'Loading…';
    try {
      if (body) {
        await api(path, body);
        if (closed) return;
        if (body.account) $('linkAccount').value = '';
      }
      const rows = (await api('/links')).filter(r => r.subject === subject);
      if (closed) return;
      list.replaceChildren();
      if (!rows.length) list.append(el('small', 'No accounts linked.'));
      for (const {id, account} of rows) {
        const row = el('article'), detail = el('div');
        detail.append(el('small', `${account.harness} / ${account.instance} · ${label(account.kind)}`),
          el('code', account.external_id));
        row.append(detail, action('Unlink', () => {
          if (confirm(`Unlink ${account.external_id} from ${display(subject)}? This keeps the cards.`)) {
            update('/links/remove', {id, subject});
          }
        }));
        list.append(row);
      }
      $('linksStatus').textContent = !body ? '' : body.account ? 'Account linked.' : 'Account unlinked. Cards unchanged.';
    } catch (err) {
      if (!closed) $('linksStatus').textContent = err.message + ' Reopen to refresh links.';
    } finally {
      busy = false;
      if (!closed) $('linkSave').disabled = false;
    }
  }
  form.onsubmit = event => {
    event.preventDefault();
    update('/links', {subject, account:{harness:$('linkHarness').value, instance:$('linkInstance').value,
      kind:$('linkKind').value, external_id:$('linkAccount').value}});
  };
  dialog.showModal();
  update();
}
// Side-by-side navigation, never a join on date, alias or similarity.
function perspectives(c, pane) {
  const people = data.cards.filter(x => x.kind === 'person' && x.observer === c.observer);
  if (!people.length) return;
  const box = el('details', '', 'compare');
  box.append(el('summary', 'Compare perspectives'), el('small',
    'Current reports only. A shared date or idea does not establish influence. No entries are copied.'));
  const picker = el('select');
  picker.setAttribute('aria-label', 'Compare with');
  picker.append(...people.map(x => new Option(display(x.subject), x.subject)));
  if (c.kind !== 'soul') picker.value = c.subject;
  const row = el('div', '', 'perspectives');
  const show = () => {
    row.replaceChildren();
    for (const x of data.cards) {
      if (x.observer !== c.observer || (x.kind !== 'soul' && x.subject !== picker.value)) continue;
      const column = el('section');
      row.append(column);
      column.append(action('Open ' + label(x.kind), () => select(x.id)), el('small', speaker(x)));
      const reports = Object.values(x.timeline).flatMap(v => v.disputed.length ? [] :
        v.current.filter(g => !g.tentative).flatMap(g => g.facts));
      reports.sort((a,b) => b.experienced.localeCompare(a.experienced) || b.id - a.id);
      if (!reports.length) column.append(el('small', 'No eligible reports.'));
      for (const f of reports.slice(0, 3)) {
        column.append(el('small', f.experienced + ' · ' + label(f.field)), el('p', f.value));
      }
    }
  };
  picker.onchange = show;
  show();
  box.append(picker, row);
  pane.append(box);
}
function lenses(c, pane) {
  for (const [key, name, hint] of [
    ['enduring', 'Enduring bond', 'Older memories · at least two different days'],
    ['atmosphere', 'Current atmosphere', 'Today and the previous 13 days · UTC'],
    ['development', 'Developmental history', 'Earlier and later experiences · look for changes and continuities'],
    ['turning_point', 'Possible turning point', 'Latest marked moment · significance then, not a lasting verdict']
  ]) {
    const v = c.lenses[key];
    if (!v) continue;
    const section = el('section', '', 'piece lens');
    section.id = 'lens-' + key;
    section.append(el('h3', name), el('small', hint));
    if (v.blocked) section.append(el('p', 'Resolve disputed memories before interpreting this period.', 'warning'));
    else {
      section.append(el('p', v.current.length ? v.summary : 'No eligible memories in this period.', 'preview'));
      if (key === 'development' && v.current.length) {
        const events = el('ol');
        for (const g of v.current) {
          const link = el('a', g.experienced + (g.turning_point ? ' · Marked' : '') + ' · ' + g.value);
          link.href = '#support-' + g.facts[0].id;
          const item = el('li');
          item.append(link);
          events.append(item);
        }
        section.append(events);
      }
      if (v.understanding) {
        section.append(el('small', v.current.length + ' selected from ' + v.available +
          ' eligible reports · offline synthesis recognizes the documented example only.'));
        section.append(understanding(c, key, v));
      } else section.append(el('small', key === 'turning_point' ?
        'Mark an approved experience in its editor.' : key === 'atmosphere' ?
        'Needs two distinct approved experiences.' : 'Needs distinct reports from at least two days.'));
    }
    pane.append(section);
  }
  if (c.kind !== 'relationship') return;
  const controls = el('details');
  controls.append(el('summary', 'Private reply context'));
  const focus = el('select');
  focus.setAttribute('aria-label', 'Reply focus');
  focus.append(new Option('No extra dimension', ''),
    ...data.fields.relationship.map(k => new Option(label(k), k)));
  const expires = identity(c.subject).expires;
  controls.append(el('small', 'Approved interpretations, boundaries and optional focus only. ' +
    (expires ? 'Last grant expires ' + date(expires) : 'No grant issued.')), focus);
  async function manage(mode) {
    const preview = mode === 'preview';
    if (!preview && !confirm((mode === 'issue' ? 'Issue a one-hour private reader and replace any existing token' :
      'Revoke the current reader') + ' for ' + title(c) + '?')) return;
    try {
      const result = preview ? await api('/preview', {subject:c.subject, purpose:'private_reply', focus:focus.value || null})
        : await api('/' + c.id + '/access', {action:mode});
      if (!preview) await refresh(true);
      if (mode === 'revoke') return notice('Reader revoked.');
      $('nextExperience').hidden = !preview;
      $('nextExperience').onclick = preview ? () => {
        $('reply').close();
        memory(c);
      } : null;
      $('replyTitle').textContent = preview ? 'Private reply · ' + title(c) : 'One-time display · keep private';
      $('payload').textContent = preview ? JSON.stringify(result, null, 2) : result.token;
      $('reply').showModal();
    } catch (err) { notice(err.message); }
  }
  controls.append(group(action('Preview context', () => manage('preview')),
    action('Issue reader', () => manage('issue')), action('Revoke reader', () => manage('revoke'))));
  pane.append(controls);
}
$('reply').onclose = () => { $('payload').textContent = ''; };
async function start() {
  notice('');
  if (scoped) {
    document.title = 'Observatory · Agent spaces';
    document.querySelector('h1').textContent = 'Agent spaces';
    $('switcher').hidden = false;
    $('demo').hidden = true;
    $('add').textContent = '+ Add person';
    $('add').onclick = () => editIdentity();
    $('configure').disabled = $('add').disabled = true;
    document.querySelector('.layout').hidden = true;
    $('newSpace').onclick = () => $('spaceDialog').showModal();
    $('spaceForm').onsubmit = async event => {
      event.preventDefault();
      $('spaceDialog').close();
      try {
        const row = await request(directory, {agent:$('agent').value});
        location.assign('/spaces?id=' + row.id);
      } catch (err) { notice(err.message); }
    };
    const rows = await request(directory);
    $('space').replaceChildren(new Option('Choose a space', ''), ...rows.map(r => new Option(r.agent, r.id)));
    $('space').onchange = () => location.assign('/spaces?id=' + $('space').value);
    if (!rows.some(r => r.id === sid)) return notice('Choose a space or create one for an agent.');
    $('space').value = sid;
    document.querySelector('.layout').hidden = false;
  }
  await refresh(true);
  if (scoped && data) $('configure').disabled = $('add').disabled = false;
  setInterval(() => { if (!document.hidden) refresh(); }, 4000);
}
start().catch(err => notice(err.message));
