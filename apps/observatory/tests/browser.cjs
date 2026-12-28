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
    page.on('dialog', dialog => dialog.accept());
    await page.locator('a[href="/cards"]').click();
    await page.locator('#demo').click();
    const click = name => page.getByRole('button', {name, exact:true}).first().click();
    await click('Card models');
    await page.locator('#routerModel').fill('local-router');
    await page.locator('#interpreterProvider').selectOption('openai');
    await page.locator('#interpreterModel').fill('cloud-interpreter');
    await click('Save roles');
    await page.locator('#pipeline').filter({hasText:'local-router'}).waitFor();
    await page.reload();
    await page.locator('#pipeline').filter({hasText:'cloud-interpreter'}).waitFor();
    assert.ok(await page.getByRole('button', {name:'Route evidence'}).first().isDisabled());
    await click('Run example rules');
    await page.locator('#runs').getByText(/Escalate/).waitFor();
    await click('Review or revise');
    await page.locator('#value').fill('Draw a map of the coast');
    await click('Approve value');
    await page.getByText('Draw a map of the coast', {exact:true}).first().waitFor();
    await click('Edit');
    await page.locator('#value').fill('<b>Chart a river</b>');
    await click('Save change');
    await page.getByText('<b>Chart a river</b>', {exact:true}).first().waitFor();
    await page.reload();
    await page.getByText('<b>Chart a river</b>', {exact:true}).first().waitFor();
    await click('Withdraw');
    await page.getByText('No approved entries yet.').waitFor();
    await page.locator('#library button').nth(1).click();
    await page.locator('.piece').filter({hasText:'Call me Kit.'}).getByText('Run example rules').click();
    await page.locator('#runs').getByText(/Propose/).waitFor();
    await click('Dismiss');
    await page.locator('#runs .dismissed').waitFor();
    await page.locator('#library button').nth(2).click();
    await page.locator('.piece').filter({hasText:'You are my mentor.'}).getByText('Run example rules').click();
    await click('Review or revise');
    await click('Approve value');
    await page.locator('#runs .accepted').waitFor();
    await page.locator('#add').click();
    await page.locator('#observer').fill('finch');
    await click('Create or open');
    await page.locator('#card h2').filter({hasText:'finch'}).waitFor();
    await click('+ Add field');
    await page.locator('#value').fill('A lighthouse keeper');
    await click('Save change');
    await page.getByText('A lighthouse keeper', {exact:true}).first().waitFor();
    await page.setViewportSize({width:390, height:844});
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    console.log('Card library: review, edit, reload, withdraw, dismiss, approve, create, mobile');
    assert.deepEqual(errors, []);
    console.log('Observatory browser: all 18 fixture decisions matched');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
