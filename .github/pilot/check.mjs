import assert from "node:assert/strict";
import {chromium} from "playwright";

const base = "http://127.0.0.1:4301";
const browser = await chromium.launch({channel:"chrome"});
try {
  for (const width of [390, 1366]) {
    const page = await browser.newPage({viewport:{width,height:820}});
    const unexpected = [];
    page.setDefaultTimeout(8000);
    await page.route("**/*",route=>{
      const url = new URL(route.request().url());
      if(url.origin === base && route.request().method()==="GET" && !url.pathname.startsWith("/api/"))
        return route.continue();
      unexpected.push(url.origin);
      return route.abort();
    });
    await page.goto(base);
    await page.waitForSelector("[data-running]",{state:"attached"});
    assert.ok(await page.evaluate(()=>document.getAnimations().length > 0));
    assert.equal(await page.locator("input[type=password],input[type=email]").count(),0);
    const start = page.getByRole("button",{name:"Preview Google role selection"});
    for (const label of ["Cancel","Student","Instructor","Organisation"]) {
      await start.click();
      const dialog = page.getByRole("dialog");
      await dialog.waitFor();
      const next = dialog.getByRole("button",{name:"Continue"});
      assert.ok(await next.isDisabled());
      assert.equal(await dialog.getByRole("radio",{checked:true}).count(),0);
      if(label==="Cancel") await dialog.getByText("Cancel").click();
      else {
        await dialog.getByRole("radio",{name:label}).check();
        await next.click();
        await page.getByText(label+" selected").waitFor();
      }
      await dialog.waitFor({state:"detached"});
    }
    await page.locator("summary").click();
    await page.getByLabel("Qualifying minutes").fill("60");
    await page.getByLabel("Regular lesson price").fill("10000");
    await page.getByText("Instructor gross").first().waitFor();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(unexpected,[]);
    assert.equal((await page.request.get(base+"/api/v1/auth/google/")).status(),404);
    assert.equal((await page.request.post(base+"/")).status(),501);
    console.log("PASS",width,"animation, roles, cancel, estimate, isolation");
    await page.close();
  }
} finally {
  await browser.close();
}
