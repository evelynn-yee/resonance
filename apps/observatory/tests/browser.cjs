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
    assert.deepEqual(errors, []);
    console.log('Observatory browser: all 18 fixture decisions matched');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
