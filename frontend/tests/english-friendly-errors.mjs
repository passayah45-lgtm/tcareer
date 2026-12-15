import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {randomUUID} from "node:crypto";
import {previewOrigin} from "./local-origin.mjs";
const {chromium}=createRequire(import.meta.url)("playwright");
const origin=previewOrigin("http://127.0.0.1:3000"), api=previewOrigin("http://127.0.0.1:8000")+"/api/v1";
const forbidden="Access restricted. You do not have permission to access this page. Please sign in with an authorized account or contact T-Career support if you believe this is a mistake.";
const missing="We couldn't find what you're looking for.";
const marker="private-test-diagnostic";
const browser=await chromium.launch({channel:"chrome"});
try {
  for(const width of [1280,390]){
    const ctx=await browser.newContext({viewport:{width,height:844},isMobile:width===390,hasTouch:width===390});
    try{
      await ctx.route(url=>![origin,new URL(api).origin].includes(url.origin),r=>r.abort());
      const page=await ctx.newPage();
      const authStatuses=[];
      page.on("response", r=>{if(r.url()===api+"/auth/token/refresh/") authStatuses.push(r.status());});
      const diagnostics=()=>console.info(width+"px path:",new URL(page.url()).pathname,"auth bootstrap statuses:",authStatuses.join(","));
      const retry=page.getByRole("button",{name:"Retry",exact:true});
      async function check(text,hasRetry=false){
        await page.getByText(text,{exact:true}).first().waitFor().catch(err=>{diagnostics();throw err;});
        assert.equal(await retry.count(),hasRetry?1:0);
        assert.doesNotMatch(await page.locator("#main-content").innerText(),/Reference:|private-test-diagnostic|Traceback|HTTP [45]\d\d/);
      }
      const bootstrap = page.waitForResponse(r => r.url() === api + "/auth/token/refresh/");
      await page.goto(origin+"/language-learning/placement");
      const initial = await bootstrap;
      console.info(width + "px anonymous bootstrap:", initial.status());
      await page.getByRole("link",{name:"Sign in to continue"}).waitFor().catch(err=>{diagnostics();throw err;});
      assert.equal(new URL(page.url()).pathname, "/language-learning/placement");
      await page.goto(origin+"/language-learning/teachers/"+randomUUID());
      await check(missing);
      await page.goto(origin+"/language-learning/teachers");
      await page.getByLabel("Teacher search (Optional)",{exact:true}).fill("no-match-"+randomUUID());
      await page.getByRole("button",{name:"Search teachers"}).click();
      await page.getByText("No published teachers match this search.").waitFor();
      const listing=url=>url.origin===new URL(api).origin && url.pathname==="/api/v1/english/teachers/";
      await page.route(listing,r=>r.abort());
      await page.reload();
      await check("We couldn't reach T-Career. Check your connection and try again.",true);
      await page.unroute(listing);
      await retry.click();
      await page.getByLabel("Verified teacher profiles").waitFor();
      await page.route(listing,r=>r.fulfill({status:503,json:{errors:{detail:marker,request_id:marker}}}));
      await page.reload();
      await check("Something went wrong. Please try again later.",true);
      await page.unroute(listing);
      const email=process.env.FIRST_EMAIL;
      assert.ok(email?.endsWith("@sprint2.example.test"));
      await page.goto(origin+"/login?next=/instructor/language-teaching");
      await page.locator("[name=email]").fill(email);
      await page.locator("[name=password]").fill(process.env.FIRST_PASSWORD);
      await page.getByRole("button",{name:"Sign in",exact:true}).click();
      const tz=page.getByLabel("Teacher timezone");
      await tz.waitFor();
      const submit=page.getByRole("button",{name:/^(Submit application|Save offer|Resubmit application)$/});
      await tz.fill("Invalid/TestTimezone");
      await submit.click();
      await check("Timezone: Enter a valid timezone, such as Asia/Kolkata.");
      assert.equal(await tz.getAttribute("aria-invalid"),"true");
      // Do not save changes to an acceptance account. Use the live API for the
      // validation above; PostgreSQL tests independently exercise real stale writes.
      await page.route(api+"/english/teaching-offer/",r=>r.fulfill({status:409,json:{errors:{code:"offer_changed",detail:marker}}}),{times:1});
      await tz.fill("UTC");
      await submit.click();
      await check("Your information has changed since you opened this page. Please reload and try again.");
      const directory=page.waitForRequest(r=>r.url()===api+"/staff/workspaces/"&&!!r.headers().authorization);
      await page.goto(origin+"/platform/english-reviews");
      await check(forbidden);
      assert.equal(await page.getByRole("button",{name:"Assessments",exact:true}).count(),0);
      assert.equal(await page.getByRole("button",{name:"Offers",exact:true}).count(),0);
      const authorization=(await directory).headers().authorization;
      for(const section of ["offers","forms"]){
        const denied=await ctx.request.get(api+"/english/reviews/"+section+"/",{headers:{authorization}});
        assert.equal(denied.status(),403);
      }
      await check(forbidden);
      await page.goto(origin+"/language-learning/placement");
      await check(forbidden);
      // An expired session stays expired across both the protected page and the login bootstrap.
      await page.route(api+"/auth/token/refresh/",r=>r.fulfill({status:401,json:{errors:{detail:marker}}}));
      await page.reload({waitUntil:"commit"});
      await check("Your session has ended. Please sign in again.");
      assert.equal(new URL(page.url()).pathname,"/login");
      console.log(width+"px: real anonymous/denied/missing/empty/validation and simulated network/service/stale/expiry branches passed.");
    }finally{await ctx.close();}
  }
}finally{await browser.close();}
