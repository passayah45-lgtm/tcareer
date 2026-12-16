import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {test} from "node:test";

const {chromium} = createRequire(import.meta.url)("playwright");
const origin = "http://127.0.0.1:3437";
for (const width of [1280, 390]) {
  test("Read-only calendar and local time conversion at " + width, async () => {
    const browser = await chromium.launch({channel:"chrome"});
    try {
      const page = await browser.newPage({viewport:{width,height:850},hasTouch:width===390,isMobile:width===390});
      const response = await page.goto(origin);
      assert.equal(response.status(), 200);
      await page.getByRole("heading", {name:"Trial lesson availability"}).waitFor();
      const times = page.locator("time");
      const read = () => times.evaluateAll(els => els.map(el => el.dateTime));
      const utc = await read();
      assert.ok(utc.length > 0);
      for (const zone of ["Asia/Kolkata","America/New_York","Africa/Conakry"]) {
        const selector = page.getByLabel("Display times in");
        await selector.selectOption(zone);
        await selector.press("Tab");
        const apply = page.getByRole("button", {name:"Show times"});
        assert.ok(await apply.evaluate(el => el === document.activeElement));
        if (width === 390) await apply.tap(); else await page.keyboard.press("Enter");
        await page.waitForURL(url => url.searchParams.get("zone") === zone);
        assert.deepEqual(await read(), utc);
        const clock = new Intl.DateTimeFormat("en-GB",{hour:"2-digit",minute:"2-digit",timeZone:zone});
        assert.ok((await times.first().innerText()).startsWith(clock.format(new Date(utc[0]))));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      assert.equal(await page.getByRole("button").count(), 1);
      assert.equal((await page.request.get(origin + "/?zone=unknown")).status(),400);
      assert.ok([403,405].includes((await page.request.post(origin)).status()));
    } finally { await browser.close(); }
  });
}
