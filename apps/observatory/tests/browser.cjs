const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({headless: true});
  try {
    const page = await browser.newPage({
      httpCredentials: {username: 'owner', password: process.env.OBSERVATORY_PASSWORD}
    });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.setDefaultTimeout(5000);
    let dismiss = false;
    page.on('dialog', dialog => dismiss ? dialog.dismiss() : dialog.accept());
    const click = name => page.getByRole('button', {name, exact:true}).click();
    page.on('request', request => {
      if (new URL(request.url()).pathname.startsWith('/api/v1/spaces') && request.headers()['x-observatory'] !== '1') {
        errors.push('Missing owner header');
      }
    });
    await page.goto(process.env.URL);
    await page.locator('#book').waitFor({state:'attached'});
    await page.getByText(/create your first observer/).waitFor();
    await page.setViewportSize({width:360, height:780});
    const fits = async () => {
      assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth &&
        [...document.querySelectorAll('dialog[open]')].every(d => d.scrollWidth <= d.clientWidth)));
    };
    const person = id => page.locator(`#people [data-subject="${id}"]`);
    const directory = page.locator('#directory summary');
    const ready = page.locator('#book:not([inert])');
    async function createSpace(agent) {
      await click('+ New space');
      await page.fill('#agent', agent);
      await click('Create space');
      await person(agent).getByText(/Observer · Revision/).waitFor();
      await ready.waitFor();
      return page.locator('#space').inputValue();
    }
    const firstSpace = await createSpace('rook');
    const health = page.locator('#health');
    await health.locator('summary').click();
    await health.getByText(/Pilot activity unavailable/).waitFor();
    await fits();
    const summary = `**/api/v1/spaces/${firstSpace}/notebook`;
    await page.route(summary, async route => {
      const response = await route.fetch(), json = await response.json();
      json.health.pilot = {started:'2026-01-01T11:00:00Z',services:{worker:'started',reader:'started',writer:'off'},
        reads:{lookups:3,hits:1,last:120,last_hit:119},writer:null,
        usage:{reflection:{calls:3,missing:1,input:1000,output:200},embedding:{calls:1,missing:0,input:50,output:0}}};
      await route.fulfill({response,json});
    });
    await click('Refresh');
    await health.getByText(/3 answered · 1 with context/).waitFor();
    const rate = name => health.getByLabel(name+' USD per million');
    await rate('reflection input').fill('2');
    await rate('reflection output').fill('10');
    await rate('embedding input').fill('0');
    await health.getByText('Partial estimate: $0.004000 · 3 of 4 calls priced · 1 without usage').waitFor();
    await fits();
    await click('Refresh'); await ready.waitFor();
    assert.equal(await rate('reflection input').inputValue(), '2');
    await rate('reflection input').fill('-5');
    await health.getByText(/1 of 4 calls priced/).waitFor();
    await page.unroute(summary);
    await click('Refresh'); await ready.waitFor();
    await health.getByText(/Pilot activity unavailable/).waitFor();
    assert.equal(await health.locator('input').count(), 0);
    await health.locator('summary').click();
    console.log('Notebook health: reported usage, missing costs, session reset and mobile layout');
    const account = async (harness, id) => {
      await page.fill('#linkHarness', harness);
      await page.fill('#linkInstance', 'Studio');
      await page.fill('#linkAccount', id);
      await click('Link account');
      await page.locator('#linksList code').filter({hasText:id}).waitFor();
      await page.getByText('Account linked.', {exact:true}).waitFor();
    };
    await click('Linked accounts for rook');
    await page.getByText('No accounts linked.').waitFor();
    assert.ok(await page.isDisabled('#linkKind'));
    assert.equal(await page.inputValue('#linkKind'), 'agent');
    await account('paper', 'agent-967');
    await click('Close');
    await click('+ Add contact');
    await page.fill('#localId', 'kit');
    await page.fill('#display', 'Kit');
    await page.fill('#aliases', 'Finch\nK');
    await fits();
    await click('Save identity');
    await person('kit').getByText('Aliases: Finch · K').waitFor();
    await ready.waitFor();
    const seed = page.locator('#seedDialog');
    for (const [kind,subject,field] of [['Soul','rook','identity'],['Person','kit','context'],['Relationship','kit','nature']]) {
      const open = () => click(`${kind} foundation for ${subject}`);
      const value = seed.locator(`input[name="${field}"]`);
      await open();
      await value.fill(`Initial ${kind}`);
      await click('+ Add theme');
      await seed.locator('[name=label]').fill('Day trips');
      await seed.locator('[name=value]').fill('Maps <b>only</b>');
      await fits();
      await click('Save foundation');
      await page.locator('#notice').filter({hasText:`Saved ${kind.toLowerCase()} foundation for ${subject}.`}).waitFor();
      await ready.waitFor();
      await open();
      assert.equal(await value.inputValue(),`Initial ${kind}`);
      await seed.locator('summary').click();
      await seed.getByText('Day trips: Maps <b>only</b>',{exact:true}).waitFor();
      assert.equal(await seed.locator('#seedCurrent b').count(),0);
      await value.fill(`Updated ${kind}`);
      await click('Save foundation');
      await seed.waitFor({state:'hidden'});
      await ready.waitFor();
      await open();
      await click('Older revision');
      await seed.getByText(/History · read only/).waitFor();
      assert.equal(await value.inputValue(),`Initial ${kind}`);
      assert.ok(await value.evaluate(node => node.readOnly));
      await click('Latest');
      await seed.getByText(/Dream #0 · Revision/).waitFor();
      assert.equal(await value.inputValue(),`Updated ${kind}`);
      await fits();
      await click('Close');
    }
    console.log('Notebook: mobile foundations, themes, preview, save, reopen and history');
    await page.fill('#search', 'finch');
    assert.equal(await page.locator('#people article').count(), 1);
    await click('Edit identity for kit');
    assert.ok(await page.locator('#localId').evaluate(node => node.readOnly));
    assert.equal(await page.inputValue('#aliases'), 'Finch\nK');
    await page.fill('#display', 'Kit <b>North</b>');
    await page.fill('#aliases', 'Finch\nK, North');
    await click('Save identity');
    await person('kit').getByText('Contact · Revision 2').waitFor();
    await ready.waitFor();
    await page.reload();
    await directory.click();
    await person('kit').getByText('Aliases: Finch · K, North').waitFor();
    await person('kit').getByText(/Kit <b>North<\/b>/).waitFor();
    await click('Linked accounts for rook');
    await page.locator('#linksList code').filter({hasText:'agent-967'}).waitFor();
    await click('Close');
    await click('Linked accounts for kit');
    await page.getByText('No accounts linked.').waitFor();
    assert.equal(await page.inputValue('#linkKind'), 'human');
    await account('paper', 'human-221');
    await page.selectOption('#linkKind', 'agent');
    const peer = 'Peer:' + 'X'.repeat(185);
    await account('other', peer);
    await fits();
    await click('Close');
    await click('Linked accounts for kit');
    const links = page.locator('#linksList');
    const unlink = links.locator('article').filter({hasText:'human-221'}).getByRole('button');
    await unlink.waitFor();
    assert.equal(await links.locator('code').count(), 2);
    await links.getByText('other / Studio · agent').waitFor();
    dismiss = true;
    await unlink.click();
    dismiss = false;
    assert.equal(await links.locator('code').count(), 2);

    // Another owner tab replaces the same exact account. The old button must not remove it.
    await page.evaluate(async sid => {
      const url = `/api/v1/spaces/${sid}/links`;
      const headers = {'X-Observatory':'1', 'Content-Type':'application/json'};
      const rows = await (await fetch(url, {headers})).json();
      const {id, subject, account} = rows.find(row => row.account.external_id === 'human-221');
      for (const [path, body] of [['/remove', {subject,id}], ['', {subject,account}]]) {
        if (!(await fetch(url + path, {method:'POST', headers, body:JSON.stringify(body)})).ok) throw Error('Link fixture failed');
      }
    }, firstSpace);
    await unlink.click();
    await page.locator('#linksDialog [role=alert]').filter({hasText:/changed or missing/}).waitFor();
    await click('Close');
    await click('Linked accounts for kit');
    await unlink.click();
    await page.getByText('Account unlinked. Stored records unchanged.').waitFor();
    assert.deepEqual(await links.locator('code').allTextContents(), [peer]);
    await click('Close');

    await click('Edit identity for kit');
    await page.evaluate(async sid => {
      const response = await fetch(`/api/v1/spaces/${sid}/identities`, {
        method:'POST', headers:{'X-Observatory':'1', 'Content-Type':'application/json'},
        body:JSON.stringify({subject:'kit',label:'Kit West',aliases:['W'],previous:2})
      });
      if (!response.ok) throw Error('Identity fixture failed');
    }, firstSpace);
    await click('Save identity');
    await page.locator('#identityDialog [role=alert]').filter({hasText:/changed/}).waitFor();
    await click('Cancel');
    await click('Refresh');
    await person('kit').getByText(/Kit West/).waitFor();
    await ready.waitFor();
    await fits();
    const secondSpace = await createSpace('owl');
    assert.notEqual(firstSpace, secondSpace);
    assert.equal(await person('kit').count(), 0);
    await click('Linked accounts for owl');
    await page.getByText('No accounts linked.').waitFor();
    await click('Close');
    await page.selectOption('#space', firstSpace);
    await ready.locator('#spaceId').filter({hasText:firstSpace}).waitFor({state:'attached'});
    await page.reload();
    await ready.waitFor();
    assert.equal(await page.inputValue('#space'), firstSpace);
    await directory.click();
    await person('kit').getByText('Contact · Revision 3').waitFor();
    await directory.click();
    console.log('Notebook: space isolation, identity revisions, aliases, exact links, stale edits, mobile');
    await page.locator('#controls summary').click();
    await click('Allow episodes');
    await page.getByText('Episode capture allowed',{exact:true}).waitFor();
    await click('Stop capture');
    await page.getByText('Capture off',{exact:true}).waitFor();
    await click('Allow capture');
    await page.getByText('Capture allowed',{exact:true}).waitFor();
    await click('Pause intake & processing');
    await page.getByText('Paused',{exact:true}).waitFor();
    assert.ok(await page.locator('#new').isDisabled());
    await click('Resume processing');
    await page.getByText('Processing permitted',{exact:true}).waitFor();
    await page.getByText('Capture off',{exact:true}).waitFor();
    await click('Dream now');
    await page.getByText(/Incremental dream requested/).waitFor();
    await click('Cancel dream');
    dismiss = true;
    await click('Full rebuild');
    dismiss = false;
    await click('Full rebuild');
    await page.getByText(/Full rebuild requested/).waitFor();
    assert.equal(await page.getByRole('button', {name:'Dream now', exact:true}).count(), 0);
    await click('Cancel dream');
    await page.getByRole('button', {name:'Dream now', exact:true}).waitFor();
    await page.locator('#compaction summary').click();
    await click('Edit settings');
    await page.check('#compactEnabled');
    await page.fill('#compactTrigger','14');
    await page.fill('#compactTarget','8');
    await fits();
    await click('Save settings');
    await page.getByText('Compaction settings saved.',{exact:true}).waitFor();
    await ready.locator('#compactPolicy').filter({hasText:'Trigger above 14 · Target: 8'}).waitFor();
    await page.locator('#compaction summary').click();
    await click('+ New report');
    await page.selectOption('#target','kit');
    await page.fill('#words','<b>First report</b>');
    await page.check('#consent');
    await click('Queue report');
    await ready.getByRole('button',{name:'Open report 1',exact:true}).waitFor();
    assert.doesNotMatch(await page.locator('#records').innerText(),/First report/);
    await click('Open report 1');
    await ready.getByText('<b>First report</b>',{exact:true}).waitFor();
    await click('Correct');
    await page.fill('#words','Only on paper');
    await page.check('#consent');
    await click('Replace report');
    await click('Open report 2');
    await ready.getByText('Only on paper',{exact:true}).waitFor();
    await click('Replaces report 1');
    await page.getByText('Original text cleared.',{exact:true}).waitFor();
    await click('Queue & review');
    await page.locator('#book:not([inert]) [data-view=queue][aria-pressed=true]').waitFor();
    assert.equal(await page.locator('#records article').count(),1);
    assert.doesNotMatch(await page.locator('#records').innerText(),/Only on paper/);
    await fits();

    // The browser harness has no inference worker. Supply only its derived
    // views; follow the citation back to the real, owner-protected report.
    const root = `/api/v1/spaces/${firstSpace}/notebook`;
    const common = {perspective:'person',subject:'kit',state:'current',created:'2026-01-02T03:04:05+00:00'};
    const reading = {...common,id:11,kind:'interpretation',receipt:2,body:'Prefers paper.',salience:0,assessed:true,dependents:[15]};
    const card = {...common,id:15,kind:'card',body:{fields:{preferences:'Paper works best.',context:'Folding.',identity:null,preferred_name:null,boundaries:null},
      citations:{preferences:[11],context:[12]},inputs:[11,12,13],themes:{},
      journal:[{value:'An unfiled thought about paper.',citations:[11],verdict:'supported'}]}};
    await page.route(url => url.pathname===root+'/records' && url.searchParams.get('view')==='cards',
      route => route.fulfill({json:{items:[card],before:null}}));
    await page.route(url => url.pathname===root+'/memory/11',route => route.fulfill({json:reading}));
    await click('Cards');
    const fields = ready.locator('#records .field');
    await fields.filter({hasText:'Paper works best.'}).waitFor();
    assert.deepEqual(await fields.nth(0).locator('button').allTextContents(),['#11']);
    assert.deepEqual(await fields.nth(1).locator('button').allTextContents(),['#12']);
    await ready.getByText('Unknown: identity, preferred name, boundaries').waitFor();
    await ready.getByText('Private reflection journal · 1').click();
    await ready.getByText('An unfiled thought about paper.').waitFor();
    await ready.getByText('#1 · supported · journal only').waitFor();
    assert.deepEqual(await ready.locator('#records details .field button').allTextContents(),['#11']);
    await fits();
    await ready.getByRole('button',{name:'#13',exact:true}).waitFor();
    await fields.nth(0).getByRole('button').click();
    await ready.getByText('Prefers paper.',{exact:true}).waitFor();
    await ready.getByText('Salience 0/100',{exact:true}).waitFor();
    assert.equal(await ready.locator('#records time').getAttribute('datetime'),reading.created);
    assert.doesNotMatch(await page.locator('#records').innerText(),/Only on paper/);
    await fits();
    await click('Original report 2');
    await ready.getByText('Only on paper',{exact:true}).waitFor();
    await click('← Back');
    await ready.getByText('Prefers paper.',{exact:true}).waitFor();
    await click('Interpretations');
    await ready.locator('#membership').waitFor();
    await page.selectOption('#membership','archived');
    await ready.getByText('No matching records.').waitFor();
    await click('Queue & review');
    await click('Withdraw');
    await page.getByText('No matching records.').waitFor();
    await click('Dreams');
    await page.setViewportSize({width:1200,height:850});
    await click('Experiences');
    await page.locator('#book:not([inert]) [data-view=events][aria-pressed=true]').waitFor();
    assert.equal(await page.locator('#records article').count(),2);
    console.log('Notebook: permissions, pause, dreaming, compaction, citations, report privacy, correction, withdrawal, mobile');
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
