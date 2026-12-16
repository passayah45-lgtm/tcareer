import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createRequire} from "node:module";
import {test} from "node:test";

const {chromium}=createRequire(import.meta.url)("playwright");
const origin="http://localhost:3442",directory="/language-learning/teachers";
const profile=directory+"/82241591-b873-420a-b814-54c3bf61d318";
const privateDir=join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private");
for(const width of [1280,390]){
  test("Public schedule and learner timezone at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    try{
      const context=await browser.newContext({viewport:{width,height:860},isMobile:width===390,hasTouch:width===390,timezoneId:"UTC"});
      const page=await context.newPage();
      const writes=[];
      page.on("request",r=>{if(r.url().includes("/api/v1/")&&!r.url().includes("/auth/")&&!["GET","OPTIONS"].includes(r.method()))writes.push(r.method());});
      await page.goto(origin+directory);
      await page.locator('a[href="'+profile+'"]').first().click();
      await page.getByRole("link",{name:"Check availability"}).click();
      const schedule=page.getByRole("region",{name:"Trial lesson schedule"});
      const city=schedule.getByLabel("City or timezone",{exact:true});
      assert.equal(await city.inputValue(),"UTC");
      const next=schedule.getByRole("button",{name:"Next week",exact:true});
      await next.click();
      await schedule.getByRole("button",{name:"Previous week"}).waitFor();
      const times=schedule.getByRole("group",{name:/^Preview times for /});
      await times.getByRole("button").first().waitFor();
      await times.getByRole("button").first().focus();await page.keyboard.press("Enter");
      await schedule.getByText("Selected for preview only. No lesson has been reserved.").waitFor();
      assert.equal(await schedule.getByRole("button",{name:/^(Book|Pay|Join)\b/i}).count(),0);
      await page.goto(origin+"/login?next="+encodeURIComponent(profile));
      const creds=JSON.parse(await readFile(join(privateDir,"schedule-learner.json"),"utf8"));
      assert.equal(creds.email,"schedule-learner@sprint3.example.test");
      await page.locator('[name=email]').fill(creds.email);
      await page.locator('[name=password]').fill(creds.password);
      await page.getByRole("button",{name:"Sign in",exact:true}).click();
      await page.waitForURL(origin+profile);
      await times.getByRole("button").first().waitFor();
      assert.equal(await city.inputValue(),"Asia/Kolkata");
      const country=schedule.getByRole("combobox",{name:"Country",exact:true});
      await country.fill("United States");await country.press("Enter");
      await city.selectOption("Pacific/Honolulu");await next.click();
      // A 09:00 UTC teaching window starts on the preceding local date in Honolulu.
      const dates=schedule.getByRole("group",{name:"Choose a local date"}).locator("button:enabled");
      await dates.first().waitFor();
      let crossed=false;
      for(let i=0;i<await dates.count()&&!crossed;i++){
        await dates.nth(i).click();
        for(const slot of await times.locator("time").all()){
          const instant=await slot.getAttribute("datetime");
          if(new Date(instant).getUTCHours()!==9)continue;
          const expected=new Intl.DateTimeFormat("en",{timeZone:"Pacific/Honolulu",weekday:"long",month:"long",day:"numeric",year:"numeric"}).format(new Date(instant));
          assert.ok((await times.getAttribute("aria-label")).endsWith(expected));
          assert.ok((await slot.innerText()).includes("11:"));
          crossed=true;break;
        }
      }
      assert.ok(crossed,"a real UTC slot must appear under the preceding local day");
      await times.getByRole("button").first().click();
      await schedule.scrollIntoViewIfNeeded();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await schedule.screenshot({path:join(privateDir,"public-schedule-"+width+".png")});
      const route="**/api/v1/english/teachers/*/availability/**";
      let release;
      const hold=new Promise(r=>{release=r;});
      await page.route(route,async r=>{await hold;await r.abort("failed");});
      await next.click();await schedule.getByText("Loading available times...").waitFor();release();
      await schedule.getByRole("button",{name:"Retry"}).waitFor();
      await page.unroute(route);
      await page.route(route,r=>r.fulfill({json:{data:{trial:"free",days:[{date:"invalid"}]}}}),{times:1});
      const malformed=page.waitForResponse(r=>r.url().includes("/availability/?"));
      await schedule.getByRole("button",{name:"Retry"}).click();await malformed;
      await schedule.getByRole("button",{name:"Retry"}).click();
      await times.getByRole("button").first().waitFor();
      await page.reload();await times.getByRole("button").first().waitFor();
      assert.equal(await city.inputValue(),"Asia/Kolkata");
      await page.goto(origin+directory+"/fc15a393-d86e-47bc-b60c-9ea3018722ab");
      await schedule.getByText(/paid trials/i).waitFor();assert.equal(await schedule.locator("time").count(),0);
      await page.goto(origin+directory+"/3d595c04-26c9-4612-9127-47ebf5d69431");
      await schedule.getByText(/No trial times are available this week/).waitFor();
      assert.deepEqual(writes,[]);
    }finally{await browser.close();}
  });
}
