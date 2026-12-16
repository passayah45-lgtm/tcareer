import assert from "node:assert/strict";
import {createRequire} from "node:module";
const {chromium} = createRequire(import.meta.url)("playwright");
const normal = new URL(process.env.TCAREER_PREVIEW_APP_ORIGIN || "http://127.0.0.1:3000").origin;
const lab = "http://127.0.0.1:3426";
const browser = await chromium.launch({channel:"chrome"});
try {
  for (const width of [1280,390]) {
    const ctx = await browser.newContext({viewport:{width,height:844}, isMobile:width===390, hasTouch:width===390});
    const page = await ctx.newPage();
    page.setDefaultTimeout(8000);
    await ctx.route("**/*", r => ["127.0.0.1","localhost"].includes(new URL(r.request().url()).hostname) ? r.continue() : r.abort());
    async function check(base,path,message,retry=false) {
      await page.goto(base+path);
      await page.getByText(message,{exact:true}).first().waitFor();
      assert.equal(await page.getByRole("link",{name:"Try again",exact:true}).count(),Number(retry));
      assert.doesNotMatch(await page.locator("body").innerText(),/Demo internal note|Traceback|Reference:|Certificate Invalid/);
    }
    await check(normal,"/courses?search=Stage%204A%20Demo","Stage 4A Demo: Foundations");
    await page.getByText("Stage 4A Demo: Analysis",{exact:true}).waitFor();
    assert.equal(await page.getByText("Stage 4A Demo: Private",{exact:true}).count(),0);
    await page.getByText("Stage 4A Demo: Foundations",{exact:true}).click();
    await page.getByRole("heading",{name:"Stage 4A Demo: Foundations"}).waitFor();
    await check(normal,"/courses/stage4a-demo-analysis","Stage 4A Demo: Analysis");
    await check(normal,"/courses?search=stage4a-no-match","No courses match your search. Try different filters.");
    for (const slug of ["private","missing"])
      await check(normal,"/courses/stage4a-demo-"+slug,"We couldn't find the course you're looking for.");
    await check(normal,"/verify/DEMO-4A-VALID","Certificate Valid");
    await page.getByText("Stage 4A Demo Student",{exact:true}).waitFor();
    assert.equal(await page.getByRole("link",{name:/Download PDF/}).count(),0);
    await check(normal,"/verify/DEMO-4A-REVOKED","This certificate has been revoked.");
    await check(normal,"/verify/DEMO-4A-UNKNOWN","No certificate was found with that number.");
    assert.equal(await page.getByRole("link",{name:"Check another certificate"}).getAttribute("href"), "/verify");
    const previousHome = await ctx.request.get(lab+"/",{maxRedirects:0});
    assert.equal(previousHome.status(),307);
    assert.equal(previousHome.headers().location, normal+"/");
    for (const code of ["DEMO-OUTAGE","DEMO-MALFORMED","DEMO-NETWORK"]) {
      await check(lab,"/verify/"+code,"We can't verify this certificate right now. Please try again later.",true);
      await check(lab,"/courses?search="+code,"We couldn't load courses right now. Please try again.",true);
      await check(lab,"/courses/"+code,"We couldn't load this course right now. Please try again.",true);
    }
    for (const [path, message, name, destination, heading] of [
      ["/courses?search=DEMO-OUTAGE","We couldn't load courses right now. Please try again.","Home","/",/Learn skills/],
      ["/verify/DEMO-OUTAGE","We can't verify this certificate right now. Please try again later.","Check another certificate","/verify","Certificate verification"],
      ["/courses/DEMO-OUTAGE","We couldn't load this course right now. Please try again.","Browse courses","/courses","Courses"],
    ]) {
      await check(lab,path,message,true);
      const retry = page.getByRole("link",{name:"Try again",exact:true});
      const reloaded = page.waitForResponse(r => r.request().resourceType() === "document" && r.url() === lab+path);
      await retry.click();
      assert.ok((await reloaded).ok());
      await page.getByText(message,{exact:true}).waitFor();
      assert.equal(page.url(), lab+path);
      await page.getByRole("link",{name,exact:true}).click();
      await page.waitForURL(normal+destination);
      await page.getByRole("heading",{name:heading,level:1}).waitFor();
    }
    await ctx.close();
    console.log(width+"px Chrome: owner preview and isolated failure URLs passed");
  }
} finally { await browser.close(); }
