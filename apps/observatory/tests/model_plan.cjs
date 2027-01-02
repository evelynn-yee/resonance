// Use with the disposable browser test server; no credentials in the page.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({headless:true});
  try {
    const page = await browser.newPage({httpCredentials:{username:'owner',password:process.env.OBSERVATORY_PASSWORD}});
    const requests = [], errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(process.env.URL+'/notebook');
    await page.getByRole('link',{name:'Model setup'}).click();
    await page.waitForSelector('#roles section');
    page.on('request',req => requests.push(req.url()));
    const roles = page.locator('#roles section');
    assert.equal(await roles.count(),10);
    const row = roles.nth(1), model = row.locator('input').first();
    await model.fill('fixture/text');
    await row.locator('summary').click();
    await row.getByLabel('tokens').fill('780');
    await page.locator('#origin').fill('http://models:8123');
    const submit = () => page.getByRole('button',{name:'Prepare commands'}).click();
    const commands = () => page.locator('#commands').inputValue();
    assert.equal(await page.locator('#folder').inputValue(), '');
    await submit(); assert.equal(await commands(), '');
    await page.locator('#folder').fill('/mnt/cache/observatory-beta/keys');
    await submit();
    assert.equal(await commands(),"bash set-model.sh '/mnt/cache/observatory-beta/keys' interpretation 'llama/fixture/text' 'tokens=780' 'origin=http://models:8123'");
    await row.locator('select').first().selectOption('openai');
    await submit();
    assert.match(await commands(), /'openai\/fixture\/text' 'tokens=780'$/);
    await model.fill("wrong'; exit"); await submit(); assert.equal(await commands(),'');
    assert.deepEqual(requests,[]); assert.deepEqual(errors,[]);
    console.log('Model worksheet: local, external, bad input and no network OK');
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
