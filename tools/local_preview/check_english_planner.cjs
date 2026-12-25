const { chromium } = require('../../frontend/node_modules/playwright');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const path = require('node:path');

(async () => {
  const browser = await chromium.launch({channel:'chrome',headless:true});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.goto(pathToFileURL(path.join(__dirname, 'english_break_even.html')).href);
    const value = id => page.locator('#'+id).innerText();
    if(!await page.inputValue('#vps')) {
      assert.equal(await value('needed'),'-');
      await page.fill('#vps','8');
      await page.fill('#domain','12');
    }
    const vps=Number(await page.inputValue('#vps')),domain=Number(await page.inputValue('#domain'));
    const target=(vps+domain/12)*8915.2232;
    for(const scheme of ['light','dark']) {
      await page.emulateMedia({colorScheme:scheme});
      for(const width of [1366,768,390,320]) {
        await page.setViewportSize({width,height:820});
        assert(await page.evaluate(()=> document.documentElement.scrollWidth<=innerWidth && document.images[0].naturalWidth>0));
        await page.screenshot({path:path.join(process.env.TCAREER_EVIDENCE_DIR,scheme+width+'.png'),fullPage:true});
      }
    }
    console.log(process.env.TCAREER_EVIDENCE_DIR);
    assert.equal(await value('needed'),String(Math.ceil(target/11500)));
    assert.equal(await value('learners'),String(Math.ceil(target/23000)));
    assert.equal(await value('unit'),'11,500 GNF');
    assert.deepEqual(await page.locator('#figures tr').nth(6).locator('td').allTextContents(),['Excluded','Excluded']);
    assert.deepEqual(await page.locator('#figures tr').nth(7).locator('td').allTextContents(),['Excluded','Excluded']);
    assert.equal(await page.locator('#figures tr:last-child td').first().innerText(),Math.round(115000-target).toLocaleString('en-US'));
    for(const [scenario,annual] of [['1',vps*12+domain],['0.5',vps*6+domain]]){
      await page.selectOption('#scenario',scenario);
      for (const tier of [25,22,20,18,15]){
        await page.selectOption('#tier',String(tier));
        const actual = await page.locator('#matrix td').allTextContents();
        const expected = [25000,50000,75000,100000].flatMap(price=>
          [0,1,2,3,5].map(fee=>String(Math.ceil(annual*8915.2232*100/(12*price*(tier-fee))))));
        assert.deepEqual(actual,expected);
      }
    }
    await page.fill('#paid','1');
    assert.equal(await value('needed'),'-');
    await page.fill('#trial','100000');
    await page.fill('#regular','0');
    await page.fill('#teachers','2');
    assert.equal(await value('needed'),'0');
    const cells=await page.locator('#figures tr td:first-of-type').allTextContents();
    assert.deepEqual(cells.slice(0,6),['0','200,000','200,000','180,000','20,000','4,000']);
    await page.fill('#refund','200000');
    await page.fill('#rate','15');
    assert.equal(await value('needed'),'Not reachable');
    await page.fill('#paid','0');
    await page.fill('#free','4');
    await page.fill('#trialCost','5000');
    await page.fill('#rate','0');
    assert.equal(await page.locator('#figures tr').nth(7).locator('td').first().innerText(),'40,000');
    await page.selectOption('#currency','USD');
    assert.equal(await value('units'),'USD');
    await page.fill('#fx','0');
    assert.equal(await value('needed'),'-');
    assert.deepEqual(errors,[]);
    console.log('200 sensitivity cells, trial economics, FX, validation and responsive layouts passed');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
