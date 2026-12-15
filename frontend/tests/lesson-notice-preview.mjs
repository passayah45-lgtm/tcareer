import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {test} from "node:test";

const {chromium}=createRequire(import.meta.url)("playwright");
const origin="http://localhost:3442";
const confirmed=process.env.TCAREER_PREVIEW_CONFIRMED_BOOKING;
const cancelled=process.env.TCAREER_PREVIEW_CANCELLED_BOOKING;

for (const width of [1280,390]) {
  for (const [label,base] of [["lesson-qa-390","/language-learning/lessons"],["booking-teacher","/instructor/language-teaching/lessons"]]) {
    test(label+" opens the right booking at "+width,async()=>{
      assert.ok(confirmed && cancelled && confirmed!==cancelled,"Supply the two verified local demo booking IDs.");
      const browser=await chromium.launch({channel:"chrome"});
      try {
        const context=await browser.newContext({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390});
        const page=await context.newPage();
        const credentials=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private",label+".json"),"utf8"));
        await page.goto(origin+"/login?next="+base+"/"+confirmed);
        await page.locator("[name=email]").fill(credentials.email);
        await page.locator("[name=password]").fill(credentials.password);
        const notes=page.waitForResponse(r=>r.url()===origin+"/api/v1/notifications/" && r.status()===200);
        await page.getByRole("button",{name:"Sign in",exact:true}).click();
        await page.waitForURL(origin+base+"/"+confirmed);
        const learner=label==="lesson-qa-390";
        const heading=learner?"Teacher: Trial Booking Demo":"Learner: Lesson QA 390";
        await page.getByRole("heading",{name:heading,exact:true}).waitFor();
        await page.getByText("Your trial lesson is confirmed.",{exact:true}).waitFor();
        const list=(await (await notes).json()).data.notifications;
        const entry=list.find(n=>n.action_url===base+"/"+cancelled);
        assert.ok(entry,"Participant must have an event for the target booking");
        assert.equal(entry.title,learner?"Trial Booking Demo cancelled your trial lesson.":
          "Lesson QA 390 accepted the proposed trial lesson time.");
        await page.getByRole("button",{name:"Notifications",exact:true}).click();
        const index=list.filter(n=>n.title===entry.title).findIndex(n=>n.id===entry.id);
        await page.getByRole("button").filter({has:page.getByText(entry.title,{exact:true})}).nth(index).click();
        await page.waitForURL(origin+base+"/"+cancelled);
        const status=page.getByText(learner?"Trial Booking Demo cancelled your trial lesson.":"You cancelled this trial lesson.",{exact:true});
        await status.waitFor();
        await page.reload();
        await status.waitFor();
        assert.deepEqual(await page.locator("ol li strong").allTextContents(),
          ["Lesson cancelled","New time agreed","New time proposed","Lesson confirmed"]);
        await page.getByRole("heading",{name:heading,exact:true}).waitFor();
        const actors=await page.locator("ol li p").allTextContents();
        assert.deepEqual(actors.map(s=>s.split(" · ")[0]),["Trial Booking Demo","Lesson QA 390","Trial Booking Demo","Lesson QA 390"]);
        assert.equal(await page.getByRole("button",{name:"Cancel lesson",exact:true}).count(),0);
        const loaded=view=>page.waitForResponse(r=>r.url().includes("/english/lessons/?") && new URL(r.url()).searchParams.get("view")===view && r.status()===200);
        for (const view of ["upcoming","cancelled","past"]) {
          let response=loaded(view);
          await page.getByRole("button",{name:view==="upcoming"?"Back to My Lessons":view==="past"?"Past":"Cancelled",exact:true}).click();
          const ids=new Set();
          for (;;) {
            const body=await (await response).json();
            for (const row of body.data) {
              ids.add(row.id);
              if(view==="upcoming") assert.equal(row.status,"confirmed");
              if(view==="cancelled") assert.equal(row.status,"cancelled");
            }
            if(!body.meta.next) break;
            response=loaded(view);
            await page.getByRole("button",{name:"Next",exact:true}).click();
          }
          assert.equal(ids.has(cancelled),view!=="upcoming");
          assert.equal(ids.has(confirmed),view==="upcoming");
        }
      } finally {await browser.close();}
    });
  }
}
