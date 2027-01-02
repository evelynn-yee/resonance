'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
function button(label, run, danger = false) {
  const b = el('button', label, danger ? 'secondary danger' : 'secondary');
  b.type = 'button';
  b.onclick = run;
  return b;
}
const row = () => el('div', null, 'nb-row');
const views = {events:'Experiences', queue:'Queue & review', interpretations:'Interpretations',
  cards:'Cards', dreams:'Dreams'};
const names = {self:'Soul', person:'Person', relationship:'Relationship'};
const chip = word => el('span', word, 'chip ' + (['current','kept','complete'].includes(word) ? 'good' :
  ['pending','review','failed'].includes(word) ? 'warn' : ''));
let sid, data, view = 'events', historyStack = [], offsets = [0], busy = false, draft;
async function api(path, body) {
  const response = await fetch(path, {method:body ? 'POST' : 'GET', cache:'no-store',
    headers:{'X-Observatory':'1', 'Content-Type':'application/json'}, body:body && JSON.stringify(body)});
  if (!response.ok) throw Error((await response.json().catch(() => null))?.detail || 'Request failed. Refresh to verify.');
  return response.json();
}
const directory = '/api/v1/spaces';
const scoped = (path, body) => api(`${directory}/${sid}${path}`, body);
const book = (path = '', body) => scoped('/notebook'+path, body);
// Serialize navigation with mutations. Never paint a previous space's late response.
async function task(fn) {
  if (busy) return;
  busy = true;
  const focus = document.activeElement;
  $('book').inert = true;
  $('space').disabled = $('refresh').disabled = $('newSpace').disabled = true;
  $('notice').textContent = '';
  const dialog = document.querySelector('dialog[open]');
  const alert = dialog?.querySelector('[role=alert]');
  if (alert) alert.textContent = '';
  const fields = dialog?.querySelectorAll(':is(button,input,select,textarea):enabled') || [];
  for (const field of fields) field.disabled = true;
  try { await fn(); }
  catch (e) {
    const destination = dialog?.open ? alert : $('notice');
    destination.textContent = e.message + ' Refresh to verify before retrying.';
    destination.scrollIntoView({block:'nearest'});
  } finally {
    for (const field of fields) field.disabled = false;
    busy = false;
    $('book').inert = false;
    $('space').disabled = !$('space').value;
    $('refresh').disabled = $('newSpace').disabled = false;
    if (dialog?.open) {
      (focus.isConnected ? focus : dialog.querySelector('button')).focus({preventScroll:true});
    } else if (!dialog && focus.isConnected && document.activeElement === document.body) {
      focus.focus({preventScroll:true});
    }
  }
}
function options(select, people, all = false) {
  const previous = select.value;
  select.replaceChildren();
  if (all) select.add(new Option('All subjects',''));
  for (const p of people) select.add(new Option(`${p.label} · ${p.subject}`, p.subject));
  if (people.some(p => p.subject === previous)) select.value = previous;
}
function overview() {
  const c = data.controls, k = data.current, e = data.events;
  $('stats').replaceChildren();
  for (const [title,value] of [['Waiting', e.pending||0], ['To review', e.review||0],
    ['Current interpretations', k.interpretation||0], ['Learned cards',k.card||0]]) {
    const card = el('article');
    card.append(el('h2',title), el('b', value));
    $('stats').append(card);
  }
  $('status').replaceChildren(chip(data.scope || 'No reports yet'), chip(c.paused ? 'Paused' : 'Processing permitted'),
    chip(c.episodes ? 'Episode capture allowed' : c.capture ? 'Capture allowed' : 'Capture off'), chip(c.recall ? 'Recall allowed' : 'Recall off'),
    chip(`${data.vectors} vectors`));
  $('clock').textContent = 'Last successful dream: ' + (c.last_success ? new Date(c.last_success*1000).toLocaleString() : 'none') +
    (c.requested ? (c.dream_mode === 'rebuild' ? ' · Full rebuild requested' : ' · Incremental dream requested') : '') + ' · Permissions are not service health checks.';
  $('new').disabled = Boolean(c.paused);
  $('switches').replaceChildren();
  function control(label, action, question) {
    $('switches').append(button(label, () => {
      if (question && !confirm(`${data.observer}: ${question}`)) return;
      task(async () => { await book('/controls', {action,generation:c.generation}); await load(); });
    }));
  }
  if (c.paused) control('Resume processing','resume','Resume queued work and any configured schedule? Capture stays off.');
  else control('Pause intake & processing','pause');
  if (c.capture) control('Stop capture','stop');
  else if (!c.paused && c.recall) {
    control('Allow capture','allow','Store eligible linked human messages only? This stores the original wording.');
    control('Allow episodes','allow_episodes','Store eligible linked human messages AND final assistant replies? Both may go to the configured models. Episodes can affect all three cards.');
  }
  if (c.recall) control('Disable recall','hide');
  else control('Allow recall','show','Allow the unified reader to return context to linked conversations?');
  if (c.requested) control('Cancel dream','cancel');
  else if (!c.paused) {
    control('Dream now','dream','Queue an incremental dream after pending reports are processed?');
    control('Full rebuild','rebuild','Rescore all current interpretations, including archived ones, and rebuild the cards? This may use substantially more model calls. Original reports stay intact. New card revisions end adjustments to older learned text.');
  }
  health();
  compaction();
  options($('subject'), data.people, true);
  const choice = $('chooseCard'), selected = choice.value;
  choice.replaceChildren(new Option(`Soul · ${data.observer}`, `soul/${data.observer}`));
  for (const p of data.people) if (p.subject !== data.observer) {
    for (const kind of ['person','relationship']) {
      choice.add(new Option(`${names[kind]} · ${p.label} (${p.subject})`,`${kind}/${p.subject}`));
    }
  }
  if ([...choice.options].some(o => o.value === selected)) choice.value = selected;
  $('spaceId').textContent = sid;
  people();
}
// Prices stay in this tab. Never carry a rate into another space or pilot run.
let rateSession, rates;
function health() {
  const {health:h, controls:c, events:e} = data, p = h.pilot;
  const stamp = value => value ? new Date(typeof value === 'number' ? value*1000 : value).toLocaleString() : 'none';
  const panel = $('healthRows');
  panel.replaceChildren();
  function line(label, detail, warn = false) {
    panel.append(el('dt', label), el('dd', detail, warn ? 'warn' : ''));
  }
  const pending = e.pending || 0, review = (e.review || 0) - h.failed;
  const attention = h.failed || h.retrying || h.dream?.failed || p?.incomplete ||
    (p && !c.paused && (pending || c.requested) && p.services.worker==='off');
  $('healthFlag').textContent = (attention ? 'Check processing · ' : 'As of ') + stamp(h.as_of);
  $('healthFlag').className = attention ? 'warn' : '';
  line('Intake', `${pending} pending (${h.retrying} retrying) · ${h.failed} failed · ${review} held for review`, h.failed || h.retrying);
  line('Latest current interpretation', stamp(h.last_interpretation));
  line('Last successful dream', stamp(c.last_success));
  const d = h.dream;
  if (d) line('Latest attempt', `${stamp(d.finished)} · ` + (d.failed ? 'Not committed — check Dreams' :
    `${d.reflection_calls} reflection calls · ${d.reused_batches} batches and ${d.reused_pairs} comparisons reused`), d.failed);
  line('Uncommitted dreams', `${h.failed_dreams} total, including cancelled runs and conflicts`);
  if (p) {
    const {services:s, writer:w, reads:r} = p;
    const state = role => ({off:'off for this space', starting:'starting', started:'startup verified'})[s[role]];
    line('Worker', `${state('worker')} · ${c.paused ? 'paused' : 'processing permitted'}`, !c.paused && (pending || c.requested) && s.worker==='off');
    line('Recall', `${c.recall ? 'Allowed' : 'Disabled'} · reader ${state('reader')}`);
    line('Linked lookups', `${r.lookups} answered · ${r.hits} with context · last lookup ${stamp(r.last)} · last with context ${stamp(r.last_hit)}`);
    const mismatch = w && ((w.mode==='episodes') !== Boolean(c.episodes) || (data.scope && data.scope!==w.scope));
    const blocked = c.capture && (!w || mismatch);
    line('Capture', `${c.capture ? (c.episodes ? 'Episodes allowed' : 'Human text allowed') : 'Disabled'} · writer ${state('writer')}` +
      (w ? ` (${w.mode}, ${w.scope})` : '') + (blocked ? ' · Check writer settings' : ''), blocked);
    if (w) line('Writer acknowledgements', `Last accepted ${stamp(w.accepted)} · last declined ${stamp(w.declined)}`);
    $('healthNote').textContent = `Pilot started ${stamp(p.started)}. Startup checks are not live probes. Lookups include empty results; a reply does not prove delivery. Accepted writes can include retries. Activity is best effort and resets on restart.`;
  } else {
    $('healthNote').textContent = 'Pilot activity unavailable. The web app alone cannot verify a worker, capture or recall. Permissions are not connection checks.';
  }
  const session = `${sid}/${p?.started}`;
  if (session !== rateSession) { rateSession = session; rates = new Map(); }
  usage(p?.usage || {}, p?.incomplete);
}
function usage(items, incomplete) {
  const container = $('roleCosts'), rows = [];
  container.replaceChildren();
  const calls = Object.values(items).reduce((n, item) => n + item.calls, 0);
  $('usageInfo').hidden = !calls;
  $('meterWarning').hidden = !incomplete;
  $('estimate').textContent = '';
  if (!calls) {
    $('usageTotal').textContent = data.health.pilot ? 'No model calls recorded this run.' : 'Pilot model usage unavailable.';
    return;
  }
  $('usageTotal').textContent = `${calls} model ${calls===1 ? 'call' : 'calls'} this run`;
  function price() {
    let cost = 0, missing = 0, covered = 0;
    for (const {item, fields} of rows) {
      const valid = fields.every(({input, tokens}) => !tokens || (input.value !== '' && input.validity.valid));
      missing += item.missing;
      if (!valid) continue;
      covered += item.calls - item.missing;
      cost += fields.reduce((sum, f) => sum + f.tokens*Number(f.input.value)/1e6, 0);
    }
    const amount = cost > 0 && cost < .000001 ? '< $0.000001' : '$' + cost.toFixed(6);
    $('estimate').textContent = (covered ? `${covered===calls && !incomplete ? 'Estimate' : 'Partial estimate'}: ${amount}` : 'Estimate unavailable') +
      ` · ${covered} of ${calls} calls priced · ${missing} without usage`;
  }
  for (const [area,item] of Object.entries(items)) {
    const name = area.replaceAll('_',' '), box = el('article'), fields = [];
    box.append(el('h3',name),el('small',`${item.calls} ${item.calls===1 ? 'call' : 'calls'} · ${item.input} in · ${item.output} out · ${item.missing} without usage`));
    const controls = row();
    for (const side of area==='embedding' ? ['input'] : ['input','output']) {
      const label = el('label', side==='input' ? 'Input rate' : 'Output rate');
      const input = el('input'), key = `${area}/${side}`;
      input.type = 'number'; input.step = 'any'; input.min = '0'; input.max = '1000000';
      input.inputMode = 'decimal'; input.placeholder = 'USD / 1M'; input.autocomplete = 'off';
      input.setAttribute('aria-label',`${name} ${side} USD per million`);
      input.value = rates.get(key) ?? '';
      input.oninput = () => { rates.set(key,input.value); price(); };
      label.append(input); controls.append(label); fields.push({input,tokens:item[side]});
    }
    box.append(controls); container.append(box); rows.push({item,fields});
  }
  price();
}
function compaction() {
  const space = sid, {enabled,trigger,target,days,archived,representatives,pinned} = data.compaction;
  const previous = {enabled,trigger,target,days};
  const active = (data.current.interpretation||0) - archived;
  $('compactStatus').textContent = `${enabled ? 'On' : 'Off'} · ${archived} archived · ${representatives} representative${representatives===1?'':'s'} · ${pinned} pinned`;
  $('compactPolicy').textContent = `${active} current interpretations outside the archive · Trigger above ${trigger} · Target: ${target} · Minimum age: ${days} days`;
  $('compactRestore').disabled = !archived;
  $('compactRestore').onclick = () => {
    if (!confirm(`${data.observer}: Restore all archived interpretations and turn off compaction?`)) return;
    task(async () => {
      checkBinding(space);
      const result = await book('/compaction/restore', {previous});
      await load();
      $('notice').textContent = `Restored ${result.restored} records. Compaction is off.`;
    });
  };
  $('compactEdit').onclick = () => {
    const dialog = $('compactDialog');
    $('compactTitle').textContent = `Compaction · ${data.observer}`;
    $('compactEnabled').checked = enabled;
    $('compactTrigger').value = trigger;
    $('compactTarget').value = target;
    $('compactDays').value = days;
    $('compactTrigger').oninput = () => { $('compactTarget').max = $('compactTrigger').valueAsNumber - 1; };
    $('compactTrigger').oninput();
    $('compactForm').onsubmit = event => {
      event.preventDefault();
      const settings = {enabled:$('compactEnabled').checked,
        trigger:$('compactTrigger').valueAsNumber, target:$('compactTarget').valueAsNumber, days:$('compactDays').valueAsNumber};
      task(async () => {
        checkBinding(space);
        await book('/compaction', {previous, settings});
        dialog.close();
        await load();
        $('notice').textContent = 'Compaction settings saved.';
      });
    };
    openForm(dialog);
  };
}
function togglePin(space,r) {
  if (r.archived_by && !confirm(`${data.observer}: Pin #${r.id} and restore it from the archive under #${r.archived_by}?`)) return;
  task(async () => {
    checkBinding(space);
    await book('/compaction/pin', {memory:r.id, pinned:!r.pinned, archived_by:r.archived_by});
    await load();
    $('notice').textContent = `Interpretation #${r.id} ${r.pinned ? 'unpinned' : 'pinned'}.`;
  });
}
function link(kind, key, label) {
  return button(label || `#${key}`, () => task(async () => {
    historyStack.push(`/${kind}/${key}`);
    await list();
    $('trail').scrollIntoView();
  }));
}
function refs(parent, label, ids) {
  if (!ids?.length) return;
  const group = row();
  group.append(el('small',label));
  for (const id of ids) group.append(link('memory',id));
  parent.append(group);
}
function resolve(record, action) {
  const message = action === 'retry' ? 'Retry this processing error using the configured models?' :
    'Withdraw this report and retire all dependent records? For a conversation this clears the entire episode across all three perspectives. This cannot be undone and is not secure erasure.';
  if (!confirm(`${data.observer} · ${record.subject}: ${message}`)) return;
  task(async () => { await book('/resolve', {event:record.event,action}); await load(); });
}
function experience(a,r) {
  const actions = row();
  // A missing source key means a list, not erasure. Only the owner detail
  // response distinguishes original wording from a cleared report.
  if (r.exchanges) {
    a.append(el('small', 'Conversation · correction or withdrawal retires the whole episode. A correction adds one manual report.'));
    for (const turn of r.exchanges) {
      a.append(el('strong', `Exchange #${turn.id}`), el('p', `Partner: ${turn.human ?? '[cleared]'}`),
        el('p', `Observer: ${turn.assistant ?? '[cleared]'}`));
    }
  } else if (Object.hasOwn(r,'source')) a.append(el('p', r.source ?? 'Original text cleared.'));
  else actions.append(link('event',r.id,`Open report ${r.id}`));
  a.append(el('small',`Receipt ${r.event} · ${r.scope}`));
  if (r.reading) actions.append(link('memory',r.reading,`Interpretation #${r.reading}`));
  for (const item of r.links) actions.append(link('event',item.id,(item.event===r.replaces?'Replaces ':'Replaced by ') + `report ${item.id}`));
  if (r.attempts) a.append(el('small',`Processing failures: ${r.attempts} ${r.reason||''}`));
  if (r.state !== 'withdrawn') {
    if (!data.controls.paused) {
      if (r.state==='review' && r.reason && r.attempts>=3 && !r.reading) actions.append(button('Retry error',()=>resolve(r,'retry')));
      actions.append(button('Correct',()=>{
        if (r.exchanges || ['grouped','abstained'].includes(r.state) || r.event.startsWith('episode:')) {
          if (!confirm('Submitting a correction retires this entire episode, including the other perspectives, and replaces it with one manual report. Continue?')) return;
        }
        edit(r);
      }));
    }
    actions.append(button('Withdraw',()=>resolve(r,'withdraw'),true));
  }
  a.append(actions);
}
function memory(a,r) {
  if (r.kind==='card') {
    const unknown = [];
    for (const [field,value] of Object.entries(r.body.fields)) {
      if (!value) { unknown.push(field.replaceAll('_',' ')); continue; }
      const section = el('div',null,'field');
      section.append(el('small',field.replaceAll('_',' ')),el('p',value));
      // A paragraph cites its own evidence, not every input considered by the dream.
      refs(section,'Cited interpretations',r.body.citations[field]);
      a.append(section);
    }
    if (unknown.length) a.append(el('small','Unknown: '+unknown.join(', ')));
    if (r.body.journal) {
      const journal = el('details');
      journal.append(el('summary',`Private reflection journal · ${r.body.journal.length}`));
      journal.append(el('small','Not sent to chat. Themed entries above are reviewed separately.'));
      const slots = new Map(Object.entries(r.body.themes).flatMap(([slot,id])=>[id].flat().map(i=>[i,slot])));
      r.body.journal.forEach((note,i)=>{
        const section = el('div',null,'field');
        section.append(el('small',`#${i+1} · ${note.verdict} · ${slots.get(i+1) || 'journal only'}`),el('p',note.value));
        refs(section,'Cited interpretations',note.citations);
        journal.append(section);
      });
      a.append(journal);
    }
  } else {
    a.append(el('p',r.body,'interpretation'),el('span',`Salience ${r.salience}/100${r.assessed?'':' · awaiting assessment'}`,'chip score'));
  }
  if (r.model) a.append(el('small',`Index: ${r.model} · ${r.revision} · ${r.dimensions} dimensions`));
  if (r.receipt || r.archived_by) {
    const actions = row();
    if (r.receipt) actions.append(link('event',r.receipt,`Original report ${r.receipt}`));
    if (r.archived_by) actions.append(link('memory',r.archived_by,`Representative #${r.archived_by}`));
    if (r.kind==='interpretation' && r.state==='current') {
      const space = sid;
      actions.append(button(r.pinned ? 'Unpin' : r.archived_by ? 'Pin & restore' : 'Pin', () => togglePin(space,r)));
    }
    a.append(actions);
  }
  refs(a,'Archived interpretations',r.members);
  if (r.kind==='card') refs(a,'All inputs',r.body.inputs);
  refs(a,'Used by',r.dependents);
}
function render(r) {
  const a = el('article'), top = row();
  a.append(top);
  if (r.trigger) {
    top.append(el('h2',`Dream ${r.id} · ${r.trigger}`),chip(r.failure?'failed':'complete'));
    a.append(el('small',r.finished),el('p',r.failure || `${r.revised} card${r.revised===1?'':'s'} revised`));
    if (r.reflection_calls != null) {
      a.append(el('small',`${r.reflection_calls} reflection calls · ${r.reused_batches} batches and ${r.reused_pairs} theme comparisons reused`));
    }
    refs(a,'Revisions',r.cards);
  } else {
    const person = data.people.find(p=>p.subject===r.subject);
    top.append(el('h2',`${names[r.perspective]} · ${person?.label||r.subject} (${r.subject})`),chip(r.state));
    if (r.archived_by) top.append(chip('archived'));
    if (r.compacted) top.append(chip('representative'));
    if (r.pinned) top.append(chip('pinned'));
    const stamp = el('time',r.observed||r.created);
    stamp.dateTime = stamp.textContent;
    const metadata = el('small',`${r.kind||'report'} #${r.id} · `);
    metadata.append(stamp);
    a.append(metadata);
    if (r.kind) memory(a,r); else experience(a,r);
  }
  if (r.kind==='interpretation') $('scoreHelp').hidden = false;
  $('records').append(a);
}
async function list() {
  $('trail').replaceChildren(); $('pages').replaceChildren(); $('records').replaceChildren();
  for (const b of $('views').children) b.setAttribute('aria-pressed',String(b.dataset.view===view));
  $('filters').hidden = view==='dreams' || historyStack.length>0;
  $('currentLabel').hidden = ['events','queue'].includes(view);
  $('membershipLabel').hidden = view!=='interpretations';
  $('scoreHelp').hidden = true;
  if (historyStack.length) {
    $('trail').append(button('← Back',()=>task(async()=>{ historyStack.pop(); await list(); })),
      button('Back to list',()=>task(async()=>{ historyStack=[]; await list(); })));
    render(await book(historyStack.at(-1)));
    return;
  }
  const qs = new URLSearchParams({view,before:offsets.at(-1),subject:$('subject').value,
    perspective:$('perspective').value,current:$('current').checked});
  if (!$('membershipLabel').hidden && $('membership').value) qs.set('membership',$('membership').value);
  const page = await book('/records?'+qs);
  if (!page.items.length) $('records').append(el('p','No matching records.'));
  page.items.forEach(render);
  if (offsets.length>1) $('pages').append(button('← Newer',()=>task(async()=>{ offsets.pop(); await list(); })));
  if (page.before) $('pages').append(button('Older →',()=>task(async()=>{ offsets.push(page.before); await list(); })));
}
async function load() {
  const summary = await book();
  if (summary.observer !== $('space').selectedOptions[0]?.textContent || sid !== $('space').value) {
    $('book').hidden = true;
    throw Error('Observer changed.');
  }
  data = summary;
  // Keep this tab on its observer after reload, without IDs in navigation URLs.
  if (history.state?.space !== sid) history.replaceState({space:sid}, '');
  overview();
  await list();
  $('book').hidden = false;
}
function reset() { historyStack=[]; offsets=[0]; }
function selectSpace() {
  sid = $('space').value;
  $('book').hidden=true;
  $('records').replaceChildren();
  $('subject').replaceChildren();
  $('perspective').value=''; $('current').checked=true; $('membership').value='';
  $('health').open = $('controls').open = $('directory').open = $('compaction').open = false;
  $('search').value = '';
  $('people').replaceChildren();
  $('chooseCard').replaceChildren();
  $('target').replaceChildren();
  data = null;
  reset();
  return load();
}
function targets() {
  options($('target'),data.people.filter(p=> (p.subject===data.observer)===($('direction').value==='self')));
  $('issue').textContent = $('target').value ? '' : 'Add a contact under Contacts & linked accounts first, or choose Soul.';
}
function edit(original) {
  $('report').reset();
  draft = {event:Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join(''),
    replaces:original?.event||null};
  $('heading').textContent = (original ? 'Correct report' : 'New report')+' · '+data.observer;
  $('direction').value=original?.perspective||'person';
  targets();
  if (original) $('target').value=original.subject;
  $('direction').disabled=$('target').disabled=Boolean(original);
  $('scope').value=data.scope||'synthetic'; $('scope').disabled=Boolean(data.scope);
  $('warning').textContent=original ? 'This retires the old report and its descendants immediately, even if the replacement is held for review.' :
    'Up to 800 printable characters, tabs or line breaks. No nonbreaking spaces or zero-width joiners. The first accepted report fixes this notebook’s origin.';
  $('submit').textContent=original?'Replace report':'Queue report';
  $('editor').showModal();
}
$('report').onsubmit = async e => {
  e.preventDefault();
  if (busy || !draft || !$('target').value) return;
  if (draft.replaces && !confirm('Retire the original and submit this correction?')) return;
  await task(async()=>{
    try {
      await book('/report',{...draft,subject:$('target').value,scope:$('scope').value,
        perspective:$('direction').value,text:$('words').value,authorized:$('consent').checked});
    } catch (error) { $('issue').textContent=error.message; return; }
    $('editor').close();
    reset(); view='events'; $('subject').value=''; $('perspective').value='';
    await load();
  });
};
for (const dialog of document.querySelectorAll('dialog')) {
  dialog.oncancel = e => { if (busy) e.preventDefault(); };
  dialog.querySelector('.cancel')?.addEventListener('click', () => dialog.close());
}
$('editor').onclose=()=>{ draft=null; $('report').reset(); };
$('new').onclick=()=>edit(); $('cancel').onclick=()=>$('editor').close();
$('direction').onchange=targets;
for (const [key,label] of Object.entries(views)) {
  const b=button(label,()=>task(async()=>{ reset(); view=key; $('membership').value=''; await load(); }));
  b.dataset.view=key;
  $('views').append(b);
}
for (const id of ['subject','perspective','current','membership']) $(id).onchange=()=>task(async()=>{reset();await list();});
$('space').onchange=()=>task(selectSpace);
$('refresh').onclick=()=>task(() => start(sid));
async function start(selected) {
  const spaces = await api(directory);
  $('space').replaceChildren(...spaces.map(s => new Option(s.agent, s.id)));
  if (selected) $('space').value = selected;
  if (!$('space').value) {
    $('book').hidden = true;
    sid = data = null;
    if (history.state?.space) history.replaceState(null, '');
    $('notice').textContent = spaces.length ? 'Space unavailable. Refresh to reload the directory.' :
      'Choose + New space to create your first observer.';
    return;
  }
  if (sid === $('space').value && data) await load();
  else await selectSpace();
}
function openForm(dialog) {
  dialog.querySelector('[role=alert]').textContent = '';
  dialog.showModal();
}
const title = word => word[0].toUpperCase() + word.slice(1).replaceAll('_',' ');
// Use the same optional card controls for creation and later foundation edits.
function seedInputs(state, fields, themes, add, readonly = false, limit = 15) {
  fields.replaceChildren(); themes.replaceChildren();
  function input(caption, value, length, box, required = false) {
    const label = el('label', caption), field = el('input');
    field.value = value || '';
    field.maxLength = length;
    field.required = required;
    field.readOnly = readonly;
    label.append(field);
    box.append(label);
    return field;
  }
  const controls = state.slots.map(name => {
    const status = state.retired?.[name];
    const field = input(title(name) + (status ? ' · ' + status + ' (inactive)' : ''), state.fields?.[name], 600, fields);
    field.name = name;
    if (status) field.readOnly = true;
    return field;
  });
  add.hidden = readonly;
  function theme(item = {}) {
    if (themes.childElementCount >= limit) return;
    const box = el('article');
    const label = input('Theme label', item.label, 64, box, true);
    const text = input('Description', item.value, 600, box, true);
    label.name = 'label'; text.name = 'value';
    if (item.status) box.append(chip(item.status === 'duplicate' ? 'Duplicate · hidden until reconsidered' : item.status + ' · inactive'));
    if (!readonly) box.append(button('Remove', () => { box.remove(); add.hidden = false; }));
    themes.append(box);
    if (themes.childElementCount >= limit) add.hidden = true;
    return label;
  }
  state.themes?.forEach((item,i) => theme({...item,status:state.theme_status[i]}));
  add.onclick = () => theme()?.focus();
  return () => ({fields:Object.fromEntries(controls.filter(f => f.value.trim()).map(f => [f.name,f.value.trim()])),
    themes:Array.from(themes.children, box => ({label:box.querySelector('[name=label]').value.trim(),
      value:box.querySelector('[name=value]').value.trim()}))});
}
$('firstContact').onchange = () => {
  $('startContact').hidden = $('startContact').disabled = !$('firstContact').checked;
};
$('newSpace').onclick = () => task(async () => {
  const schema = await api(directory + '/starting'), cards = {};
  const dialog = $('spaceDialog'), form = $('spaceForm');
  form.reset(); $('firstContact').onchange();
  for (const [kind,slots] of Object.entries(schema.slots)) {
    const section = $('start'+title(kind));
    section.open = false;
    const fields = el('div',null,'starting'), themes = el('div',null,'starting'), add = button('+ Add theme');
    section.append(fields,themes,add);
    cards[kind] = seedInputs({slots},fields,themes,add,false,schema.themes);
  }
  dialog.onclose = () => {
    for (const section of form.querySelectorAll('details')) section.replaceChildren(section.firstElementChild);
    form.reset(); form.onsubmit = null;
  };
  form.onsubmit = event => {
    event.preventDefault();
    const payload = {agent:$('agent').value,soul:cards.soul()};
    if ($('firstContact').checked) payload.contact = {subject:$('firstId').value,label:$('firstName').value.trim(),
      person:cards.person(),relationship:cards.relationship()};
    task(async () => {
      const created = await api(directory,payload);
      dialog.close();
      await start(created.id);
      $('directory').open = true;
    });
  };
  openForm(dialog);
});

function people() {
  const query = $('search').value.toLowerCase().trim();
  const list = $('people');
  list.replaceChildren();
  for (const person of data.people) {
    const {subject, label, aliases, version} = person;
    if (![subject, label, ...aliases].some(term => term.toLowerCase().includes(query))) continue;
    const entry = el('article', null, 'nb-row spread'), info = el('div'), actions = row();
    entry.dataset.subject = subject;
    const name = el('h2', label);
    name.append(' · ', el('code', subject));
    info.append(name, el('small', `${subject === data.observer ? 'Observer' : 'Contact'} · Revision ${version}`));
    if (aliases.length) info.append(el('small', 'Aliases: ' + aliases.join(' · ')));
    const edit = button('Edit identity', () => identity(person));
    const links = button('Linked accounts', () => accounts(person));
    edit.setAttribute('aria-label', `Edit identity for ${subject}`);
    links.setAttribute('aria-label', `Linked accounts for ${subject}`);
    actions.append(edit, links);
    for (const kind of subject === data.observer ? ['soul'] : ['person','relationship']) {
      const label = kind[0].toUpperCase() + kind.slice(1);
      const b = button(label + ' foundation', () => task(() => foundation(person, kind)));
      b.setAttribute('aria-label', `${label} foundation for ${subject}`);
      actions.append(b);
    }
    entry.append(info, actions);
    list.append(entry);
  }
  if (!list.childElementCount) list.append(el('p','No matching identities.'));
}
$('search').oninput = people;
$('addContact').onclick = () => identity();
// Edits belong to the snapshot the owner opened, not a later selection or label.
function checkBinding(space, person) {
  if (sid !== space || $('space').value !== space || !data || (person && !data.people.includes(person))) {
    throw Error('Selection changed. Close this dialog.');
  }
}
$('openCard').onclick = () => task(async () => {
  const space = sid, [kind,subject] = $('chooseCard').value.split('/');
  const person = data.people.find(p => p.subject===subject);
  const dialog = $('cardDialog'), entries = $('cardEntries'), links = $('cardLinks');
  const state = await book('/foundations?' + new URLSearchParams({subject,kind}));
  $('cardTitle').textContent = `${title(kind)} · ${person.label} (${subject})`;
  $('cardForm').onsubmit = e => e.preventDefault();
  function paint(snapshot, status = '') {
    checkBinding(space,person);
    if (snapshot.kind!==kind || snapshot.subject!==subject) throw Error('Mismatched card.');
    const {version,card,blocked} = snapshot;
    links.replaceChildren(button('Foundation & history', () => task(async () => {
      checkBinding(space,person);
      dialog.close();
      await foundation(person,kind);
    })));
    if (card) {
      const original = link('memory',card,`Learned record #${card}`);
      original.addEventListener('click', () => dialog.close());
      links.append(original);
    }
    $('cardMeta').textContent = `${data.observer}’s notebook · Owner revision ${version} · ` +
      (data.controls.recall ? 'Delivery requires eligible links.' : 'Recall is off.');
    $('cardStatus').textContent = status;
    entries.replaceChildren();
    if (blocked) entries.append(el('p','Waiting for review or a dream. Adjustments are unavailable.'));
    else if (!snapshot.entries.length) entries.append(el('p','No visible values. Add starting descriptions under Foundation & history.'));
    for (const entry of snapshot.entries) {
      const {field,source,original,value,adjusted,editable,slot} = entry;
      const origin = source==='learned' ? 'Learned' : 'Authored';
      const box = el('article'), heading = row(), actions = row();
      const badge = chip(adjusted ? 'Owner override' : origin);
      if (adjusted) badge.classList.add('adjusted');
      heading.append(el('h2',title(slot)),badge);
      box.append(heading,el('p',value ?? 'Cleared · hidden from this card'));
      if (adjusted) box.append(el('small',`${origin} original: ${original}`));
      if (!editable) box.append(el('small','Protected value · cannot override a permission or withdrawal.'));
      function save(action, text) {
        if (busy || !confirm(`${title(action)} ${title(slot)} on the ${kind} card for ${subject} in ${data.observer}’s notebook? Original records are kept.`)) return;
        task(async () => {
          checkBinding(space,person);
          const next = await book('/foundations/override',{subject,kind,card,previous:version,field,source,action,value:text});
          paint(next,`${title(slot)} · ${action==='reset' ? 'Original restored.' : action==='clear' ? 'Value hidden.' : 'Override saved.'}`);
          $('cardStatus').scrollIntoView({block:'nearest'});
        });
      }
      if (editable) {
        actions.append(button('Tweak', () => {
          const label = el('label','Owner wording · up to 600 characters / 800 bytes'), input = el('input');
          input.maxLength = 600;
          input.value = value ?? original;
          label.append(input);
          const apply = button('Save tweak', () => {
            if (!input.value.trim()) return input.focus();
            save('tweak',input.value.trim());
          });
          const edit = row();
          edit.append(apply,button('Cancel', () => {label.remove(); edit.remove(); actions.hidden = false;}));
          input.onkeydown = e => { if (e.key==='Enter') {e.preventDefault(); apply.click();} };
          actions.hidden = true;
          box.append(label,edit);
          input.focus();
        }));
        if (value!==null) actions.append(button('Clear', () => save('clear'),true));
        if (adjusted) actions.append(button('Reset', () => save('reset')));
        box.append(actions);
      }
      entries.append(box);
    }
  }
  paint(state);
  dialog.onclose = () => {
    entries.replaceChildren(); links.replaceChildren();
    $('cardTitle').textContent = $('cardStatus').textContent = $('cardMeta').textContent = '';
    dialog.onclose = null;
  };
  openForm(dialog);
  dialog.scrollTop = 0;
});
async function foundation(person, kind, before) {
  const space = sid, dialog = $('seedDialog'), subject = person.subject;
  checkBinding(space, person);
  const qs = new URLSearchParams({subject,kind});
  if (before) qs.set('before', before);
  const state = await book('/foundations?' + qs);
  checkBinding(space, person);
  if (state.subject !== subject || state.kind !== kind) throw Error('Mismatched foundation.');
  $('seedTitle').textContent = `${title(kind)} · ${person.label} (${subject})`;
  $('seedMeta').textContent = (before ? 'History · read only · ' : 'Dream #0 · ') +
    (state.version ? `Revision ${state.version} · ${state.dream ? 'Dream ' + state.dream : 'Owner'} · ${new Date(state.created).toLocaleString()}` : 'No starting values yet');
  const fields = $('seedFields'), themes = $('seedThemes'), current = $('seedCurrent'), history = $('seedHistory');
  for (const node of [fields,themes,current,history]) node.replaceChildren();
  $('seedPreview').open = false;
  $('seedSave').hidden = Boolean(before);
  const read = seedInputs(state,fields,themes,$('addTheme'),Boolean(before));
  const changes = $('seedOverrides');
  changes.replaceChildren();
  if (state.overrides) {
    changes.append(el('h2','Owner overrides in this revision'));
    for (const source of ['authored','learned']) {
      for (const [field,value] of Object.entries(state.overrides[source])) {
        const expired = state.overrides.card!==state.card ? ' · expired' : '';
        const base = source==='learned' ? `Learned #${state.overrides.card}${expired}` : 'Starting card';
        changes.append(el('small',`${base} · ${field}`),el('p',value ?? 'Cleared'));
      }
    }
    changes.append(el('small','Overrides apply only to the matching original. View & edit card shows active values.'));
  }
  for (const [field,[entry]] of Object.entries(state.current)) {
    const origin = state.entries.find(e => e.slot===field)?.adjusted ? 'Owner override' : entry.foundation ? 'Foundation' : 'Learned';
    current.append(el('small',`${title(field)} · ${origin}`),el('p',entry.foundation ?? entry.tentative));
  }
  if (!current.childElementCount) current.append(el('p','No visible values.'));
  current.append(el('small','Saved projection before your edits. Actual delivery requires linked accounts and enabled recall.'));
  if (state.older) history.append(button('Older revision', () => task(() => foundation(person, kind, state.version))));
  if (before) history.append(button('Latest', () => task(() => foundation(person, kind))));
  $('seedForm').onsubmit = event => {
    event.preventDefault();
    if (before || busy) return;
    const payload = {subject, kind, previous:state.version, card:state.card, ...read()};
    if (!confirm(`Save the ${kind} foundation for ${subject} in ${data.observer}’s notebook? It can appear on eligible linked turns. Earlier versions are kept.`)) return;
    task(async () => {
      checkBinding(space,person);
      await book('/foundations',payload);
      dialog.close();
      $('notice').textContent = `Saved ${kind} foundation for ${subject}.`;
    });
  };
  dialog.onclose = () => {
    for (const node of [fields,themes,current,history,changes]) node.replaceChildren();
    $('seedForm').onsubmit = $('addTheme').onclick = null;
    dialog.onclose = null;
  };
  if (!dialog.open) openForm(dialog);
  dialog.scrollTop = 0;
}
function identity(person) {
  const space = sid, dialog = $('identityDialog');
  $('identityTitle').textContent = person ? `Edit identity · ${data.observer} · revision ${person.version}` :
    `Add contact · ${data.observer}`;
  $('localId').readOnly = Boolean(person);
  $('localId').value = person?.subject || '';
  $('display').value = person?.label || '';
  $('aliases').value = person?.aliases.join('\n') || '';
  $('identityForm').onsubmit = event => {
    event.preventDefault();
    const subject = person?.subject ?? $('localId').value;
    const label = $('display').value.trim();
    const aliases = $('aliases').value.split('\n').map(s => s.trim()).filter(Boolean);
    if (!label || aliases.length > 12 || aliases.some(a => a.length > 64)) {
      dialog.querySelector('[role=alert]').textContent = 'Enter a name and up to 12 aliases of up to 64 characters each.';
      return;
    }
    if (person && !confirm(`Update the name and aliases for ${subject} in ${data.observer}’s space? This keeps all records and links.`)) return;
    task(async () => {
      checkBinding(space, person);
      const result = await scoped('/identities', {subject, label, aliases, previous:person?.version ?? 0});
      dialog.close();
      data.people = result.people;
      $('search').value = '';
      overview();
      await list();
      $('notice').textContent = `Saved identity: ${subject}.`;
    });
  };
  openForm(dialog);
}
function accounts(person) {
  const space = sid, observer = data.observer, {subject} = person;
  const dialog = $('linksDialog'), list = $('linksList'), status = $('linksStatus');
  const self = subject === observer;
  $('linksForm').reset();
  $('linkKind').value = self ? 'agent' : 'human';
  $('linkKind').disabled = self;
  $('linksTitle').textContent = `Linked accounts · ${subject}`;
  $('linksHelp').textContent = self ? `These responding agent accounts select ${observer}’s space.` :
    `These accounts identify ${person.label} (${subject}) only in ${observer}’s space.`;
  dialog.onclose = () => { list.replaceChildren(); $('linksForm').reset(); };
  function update(account, id) {
    if (account) {
      const target = `${account.harness} / ${account.instance} / ${account.kind} / ${account.external_id}`;
      const question = id ? `Unlink ${target} from ${subject} in ${observer}’s space? Stored records stay here.` :
        `Link ${target} to ${subject} in ${observer}’s space? This may enable recall or capture under existing permissions.`;
      if (!confirm(question)) return;
    }
    task(async () => {
      checkBinding(space, person);
      list.replaceChildren();
      status.textContent = account ? 'Saving…' : 'Loading…';
      try {
        if (account) {
          const current = await book();
          if (current.observer !== observer || !current.people.some(p => p.subject === subject && p.version === person.version)) {
            throw Error('Identity changed. Close this dialog.');
          }
          // The server checks the exact link incarnation even after unlink/relink.
          if (id) await scoped('/links/remove', {subject, id});
          else {
            await scoped('/links', {subject, account});
            $('linkAccount').value = '';
          }
        }
        const links = (await scoped('/links')).filter(item => item.subject === subject);
        if (!links.length) list.append(el('small', 'No accounts linked.'));
        for (const link of links) {
          const a = link.account, entry = el('article', null, 'nb-row spread'), info = el('div');
          info.append(el('small', `${a.harness} / ${a.instance} · ${a.kind}`), el('code', a.external_id));
          const remove = button('Unlink', () => update(a, link.id), true);
          remove.setAttribute('aria-label', `Unlink ${a.kind} ${a.external_id} on ${a.harness} / ${a.instance}`);
          entry.append(info, remove);
          list.append(entry);
        }
        status.textContent = !account ? '' : id ? 'Account unlinked. Stored records unchanged.' : 'Account linked.';
      } catch (error) {
        status.textContent = 'Close and reopen to reload linked accounts.';
        throw error;
      }
    });
  }
  $('linksForm').onsubmit = event => {
    event.preventDefault();
    update({harness:$('linkHarness').value, instance:$('linkInstance').value,
      kind:self ? 'agent' : $('linkKind').value, external_id:$('linkAccount').value});
  };
  openForm(dialog);
  update();
}
task(() => start(history.state?.space));
