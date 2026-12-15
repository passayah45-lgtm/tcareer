import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createRequire} from "node:module";
import {test} from "node:test";
import {previewOrigin} from "./local-origin.mjs";

const {chromium}=createRequire(import.meta.url)("playwright");
const fixture=process.env.TCAREER_TEST_API?JSON.parse(process.env.TCAREER_BOOKING_FIXTURE):null;
if(fixture)assert.ok(process.env.TEST_LOCAL_ORIGIN,"Use the test-owned same-origin proxy.");
const origin=previewOrigin("http://localhost:3442"),profile="/language-learning/teachers/"+(fixture?.offer||"d993f341-083d-4825-91f0-6d038849f241");
const route="**/api/v1/english/trial-bookings/requests/**";
const privateDir=join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private");
for(const width of [1280,390]){
  test("Reviewed and confirmed free trial at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    try{
      const start=async(label)=>{
        const ctx=await browser.newContext({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390});
        const p=await ctx.newPage();
        const creds=fixture?fixture[label]:JSON.parse(await readFile(join(privateDir,label+".json"),"utf8"));
        await p.goto(origin+"/login?next="+encodeURIComponent(profile));
        await p.locator("[name=email]").fill(creds.email);await p.locator("[name=password]").fill(creds.password);
        await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+profile);
        await p.getByRole("link",{name:"Check availability"}).click();
        const first=p.getByRole("group",{name:/^Preview times for /}).getByRole("button").first();
        await first.click();
        const instant=await first.locator("time").getAttribute("datetime");
        await p.getByRole("button",{name:"Review free trial"}).click();
        await p.getByRole("heading",{name:"Review your free trial"}).waitFor();
        assert.ok(await p.getByText("Free Trial · 0 USD").isVisible());
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return {p,instant};
      };
      const a=await start("booking-learner"),b=await start("booking-peer");
      assert.equal(a.instant,b.instant);
      let posts=0,reads=0,committed=false;
      await a.p.route(route,async r=>{
        if(r.request().method()!=="POST"){reads++;return r.continue();}
        posts++;
        if(width!==390)return r.continue();
        const response=await r.fetch();
        committed=response.status()===201;
        await r.abort("failed");
      });
      await a.p.getByRole("button",{name:"Confirm free trial"}).click();
      await a.p.getByRole("heading",{name:"Your trial lesson is confirmed."}).waitFor();
      assert.equal(posts,1);
      if(width===390){assert.ok(committed);assert.ok(reads>0);}
      await b.p.getByRole("button",{name:"Confirm free trial"}).click();
      await b.p.getByText("That time was just booked. Please choose another.").waitFor();
      await b.p.getByRole("button",{name:"Back to availability"}).click();
      await b.p.getByRole("group",{name:/^Preview times for /}).waitFor();
      await b.p.waitForFunction(t=>![...document.querySelectorAll("time")].some(n=>n.dateTime===t),a.instant);
    }finally{await browser.close();}
  });
}
