import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {test} from "node:test";

const {chromium} = createRequire(import.meta.url)("playwright");
const origin = "http://localhost:3442";
const history = "/settings/notifications";
for (const width of [1280, 390]) {
  for (const [account, destination] of [
    ["lesson-qa-390", "/language-learning/lessons"],
    ["booking-teacher", "/instructor/language-teaching/lessons"],
  ]) {
    test(account + " signs in and reads existing lesson mail at " + width, async () => {
      const browser = await chromium.launch({channel:"chrome"});
      try {
        const ctx = await browser.newContext({viewport:{width,height:850}, isMobile:width===390, hasTouch:width===390});
        const page = await ctx.newPage();
        const creds = JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private",account+".json"),"utf8"));
        assert.equal(creds.email, account+"@sprint3.example.test");
        await page.goto(origin+"/login?next="+history);
        await page.locator("[name=email]").fill(creds.email);
        await page.locator("[name=password]").fill(creds.password);
        const signedIn = page.waitForResponse(r=>r.url()===origin+"/api/v1/auth/login/" && r.request().method()==="POST");
        await page.getByRole("button",{name:"Sign in",exact:true}).click();
        assert.equal((await signedIn).status(),200);
        await page.waitForURL(origin+history);
        const cookies = await ctx.cookies();
        assert.ok(cookies.some(c=>c.name==="tcareer_refresh" && c.httpOnly));
        assert.ok(cookies.some(c=>c.name==="tcareer_csrf"));
        const refreshed = page.waitForResponse(r=>r.url()===origin+"/api/v1/auth/token/refresh/" && r.status()===200);
        const loaded = page.waitForResponse(r=>r.url()===origin+"/api/v1/notifications/delivery-history/" && r.status()===200);
        await page.reload();
        await refreshed;
        await loaded;
        const receipt = page.locator("details").filter({has:page.getByRole("link",{name:"Open My Lessons",includeHidden:true})});
        const message = page.locator("details").filter({hasText:"Your English trial lesson is confirmed"}).first();
        await message.locator("summary").click();
        await message.getByRole("link",{name:"Open My Lessons"}).waitFor();
        assert.match(await message.innerText(),/Duration: \d+ minutes/);
        assert.match(await message.innerText(),/Timezone: /);
        assert.ok(await receipt.count()>0);
        await message.getByRole("link",{name:"Open My Lessons"}).click();
        await page.waitForURL(origin+destination);
      } finally { await browser.close(); }
    });
  }
}
