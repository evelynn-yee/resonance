// Use a fresh, synthetic notebook and the same environment as tests/browser.cjs.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({headless:true});
  try {
    const page = await browser.newPage({viewport:{width:360,height:780},
      httpCredentials:{username:'owner',password:process.env.OBSERVATORY_PASSWORD}});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('dialog', d => d.accept());
    page.setDefaultTimeout(5000);
    const click = name => page.getByRole('button',{name,exact:true}).click();
    const fits = async () => assert.ok(await page.evaluate(() => document.body.scrollWidth<=innerWidth &&
      [...document.querySelectorAll('dialog[open]')].every(d => d.scrollWidth<=d.clientWidth)));
    await page.goto(process.env.URL+'/notebook');
    await click('+ New space');
    await page.fill('#agent','wren');
    await page.click('#startSoul summary');
    await page.fill('#startSoul [name=values]','Careful phrasing');
    await page.check('#firstContact');
    await page.fill('#firstId','kit');
    await page.fill('#firstName','Kit');
    await page.click('#startPerson summary');
    await page.fill('#startPerson [name=context]','Collects <b>maps</b>');
    await page.click('#startRelationship summary');
    await page.locator('#startRelationship').getByText('+ Add theme').click();
    await page.fill('#startRelationship [name=label]','Shared reading');
    await page.fill('#startRelationship [name=value]','Early atlases');
    await fits();
    await click('Create space');
    await page.locator('#book:not([inert]) #people [data-subject=kit]').waitFor();
    for (const [choice,value] of [['soul/wren','Careful phrasing'],['relationship/kit','Shared reading: Early atlases']]) {
      await page.selectOption('#chooseCard',choice);
      await click('View & edit card');
      await page.locator('#cardEntries').getByText(value,{exact:true}).waitFor();
      await click('Close');
    }
    await page.selectOption('#chooseCard','person/kit');
    await click('View & edit card');
    const list = page.locator('#cardEntries');
    await list.getByText('Collects <b>maps</b>',{exact:true}).waitFor();
    assert.equal(await list.locator('b').count(),0);
    await click('Tweak');
    await list.locator('input').fill('Collects paper maps');
    await click('Save tweak');
    await list.getByText('Owner override',{exact:true}).waitFor();
    await list.getByText('Authored original: Collects <b>maps</b>',{exact:true}).waitFor();
    await fits();
    await click('Clear');
    await list.getByText(/hidden from this card/).waitFor();
    await click('Reset');
    await list.getByText('Collects <b>maps</b>',{exact:true}).waitFor();
    await click('Foundation & history');
    await click('Older revision');
    await page.locator('#seedOverrides').getByText('Cleared',{exact:true}).waitFor();
    await click('Older revision');
    await page.locator('#seedOverrides').getByText('Collects paper maps',{exact:true}).waitFor();
    await fits();
    await click('Close');
    await click('View & edit card');
    await click('Tweak');
    await list.locator('input').fill('Stale edit');
    const status = await page.evaluate(async () => {
      const path = `/api/v1/spaces/${document.querySelector('#space').value}/notebook/foundations`;
      const headers = {'Content-Type':'application/json','X-Observatory':'1'};
      const {subject,kind,card,version} = await (await fetch(path+'?kind=person&subject=kit',{headers})).json();
      return (await fetch(path+'/override',{method:'POST',headers,body:JSON.stringify({
        subject,kind,previous:version,card,field:'context',source:'authored',action:'tweak',value:'Other tab'
      })})).status;
    });
    assert.equal(status,200);
    await click('Save tweak');
    await page.locator('#cardDialog [role=alert]').filter({hasText:'Card changed'}).waitFor();
    await click('Close');
    await click('View & edit card');
    await list.getByText('Other tab',{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('Mobile starting cards, current card edits, reset, attribution and owner history OK');
  } finally { await browser.close(); }
})();
