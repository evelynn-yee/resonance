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
    await page.goto(process.env.URL);
    assert.match(await page.title(), /^Observatory/);
    await page.locator('#examples').click();
    await page.waitForFunction(() => document.querySelector('#results').textContent.includes('18/18 matched'));
    page.setDefaultTimeout(5000);
    let dismiss = false;
    page.on('dialog', dialog => dismiss ? dialog.dismiss() : dialog.accept());
    const click = name => page.getByRole('button', {name, exact:true}).click();
    page.on('request', request => {
      if (new URL(request.url()).pathname.startsWith('/api/v1/spaces') && request.headers()['x-observatory'] !== '1') {
        errors.push('Missing owner header');
      }
    });
    await page.locator('a[href="/notebook"]').click();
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
    await click('Allow capture');
    await page.getByText('Capture allowed',{exact:true}).waitFor();
    await click('Pause intake & processing');
    await page.getByText('Paused',{exact:true}).waitFor();
    assert.ok(await page.locator('#new').isDisabled());
    await click('Resume processing');
    await page.getByText('Processing permitted',{exact:true}).waitFor();
    await page.getByText('Capture off',{exact:true}).waitFor();
    await click('Request dream');
    await click('Cancel dream');
    await click('+ New report');
    await page.selectOption('#target','kit');
    await page.fill('#words','<b>First report</b>');
    await page.check('#consent');
    await click('Queue report');
    await page.getByText('<b>First report</b>',{exact:true}).waitFor();
    await click('Correct');
    await page.fill('#words','Only on paper');
    await page.check('#consent');
    await click('Replace report');
    await page.getByText('Only on paper',{exact:true}).waitFor();
    await page.getByText('Original text cleared.',{exact:true}).waitFor();
    await click('Queue & review');
    await page.locator('#book:not([inert]) [data-view=queue][aria-pressed=true]').waitFor();
    assert.equal(await page.locator('#records article').count(),1);
    await page.setViewportSize({width:360,height:780});
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    await click('Withdraw');
    await page.getByText('No matching records.').waitFor();
    await click('Dreams');
    await page.setViewportSize({width:1200,height:850});
    await click('Experiences');
    await page.locator('#book:not([inert]) [data-view=events][aria-pressed=true]').waitFor();
    assert.equal(await page.locator('#records article').count(),2);
    console.log('Notebook: permissions, pause, dreaming, raw text, correction, review, withdrawal, mobile');
    assert.deepEqual(errors, []);
    console.log('Observatory browser: all 18 fixture decisions matched');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
