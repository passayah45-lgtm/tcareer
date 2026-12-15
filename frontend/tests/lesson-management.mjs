import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createRequire} from "node:module";
import {test} from "node:test";
const {chromium}=createRequire(import.meta.url)("playwright");
const origin="http://localhost:3442",profile="/language-learning/teachers/d993f341-083d-4825-91f0-6d038849f241";
const learner="/language-learning/lessons",teacher="/instructor/language-teaching/lessons";
const folder=join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private");
for(const width of [1280,390]){
  test("Independent participants manage a newly booked lesson at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    try{
      async function login(label,path){
        const ctx=await browser.newContext({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390,timezoneId:"Asia/Kolkata"});
        const p=await ctx.newPage(),creds=JSON.parse(await readFile(join(folder,label+".json"),"utf8"));
        await p.goto(origin+"/login?next="+encodeURIComponent(path));
        await p.locator("[name=email]").fill(creds.email);await p.locator("[name=password]").fill(creds.password);
        const loginResponse=p.waitForResponse(r=>r.url().includes("/auth/login/")&&r.request().method()==="POST");
        await p.getByRole("button",{name:"Sign in",exact:true}).click();
        assert.equal((await loginResponse).status(),200,"Local sign-in must succeed");await p.waitForURL(origin+path);
        return p;
      }
      const l=await login("lesson-qa-"+width,profile);
      await l.getByRole("button",{name:"Next week",exact:true}).click();
      const slots=l.getByRole("group",{name:/^Preview times for /});
      const first=slots.getByRole("button").first();
      await first.click();
      const chosen=await first.locator("time").getAttribute("datetime");
      await l.getByRole("button",{name:"Review free trial"}).click();
      await l.getByRole("button",{name:"Confirm free trial"}).click();
      await l.getByRole("heading",{name:"Your trial lesson is confirmed."}).waitFor();
      await l.goto(origin+learner);
      const t=await login("booking-teacher",teacher);
      async function open(p,participant,instant,zone){
        const row=p.getByRole("article").filter({hasText:participant}).filter({hasText:zone})
          .filter({has:p.locator('time[datetime="'+new Date(instant).toISOString()+'"]')});
        await p.locator("article").first().waitFor();
        while(!await row.count()&&await p.getByRole("button",{name:"Next",exact:true}).isEnabled({timeout:1000}).catch(()=>false)){
          const r=p.waitForResponse(v=>v.url().includes("/english/lessons/?"));await p.getByRole("button",{name:"Next",exact:true}).click();await r;await p.locator("article").first().waitFor();
        }
        await row.getByRole("link",{name:"Lesson details"}).click();
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      const studentName="Lesson QA "+width;
      await open(l,"Trial Booking Demo",chosen,"Asia/Kolkata");await open(t,studentName,chosen,"UTC");
      await t.getByRole("button",{name:"Propose a new time"}).click();
      await t.getByRole("dialog",{name:"Propose a new time"}).waitFor();
      await t.getByLabel("Week",{exact:true}).selectOption("2");
      const times=t.getByLabel("Available time");await times.locator("option").nth(1).waitFor({state:"attached"});
      const moved=await times.locator("option").nth(1).getAttribute("value");await times.selectOption(moved);
      await t.getByLabel("Reason shared").fill("A different practice time");
      await t.getByRole("button",{name:"Send proposal"}).click();await t.getByText("Your proposal has been sent.").waitFor();
      await l.goto(origin+learner);await open(l,"Trial Booking Demo",chosen,"Asia/Kolkata");
      await l.getByRole("button",{name:"Accept new time"}).click();await l.getByText("The new lesson time is confirmed.").waitFor();
      await t.goto(origin+teacher);await open(t,studentName,moved,"UTC");
      await t.getByRole("button",{name:"Cancel lesson",exact:true}).click();
      await t.getByRole("button",{name:"Keep lesson"}).click();await t.getByRole("button",{name:"Cancel lesson",exact:true}).click();
      await t.getByLabel("Private cancellation reason").fill("Private local QA reason");
      const cancelled=t.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/actions/"));
      await t.getByRole("button",{name:"Confirm cancellation"}).click();await t.getByText("Your lesson is cancelled.").waitFor();
      const bookingId=new URL((await cancelled).url()).pathname.split("/").at(-3);
      await l.goto(origin+learner);
      const cancelledPage=()=>l.waitForResponse(r=>r.url().includes("/english/lessons/?")&&new URL(r.url()).searchParams.get("view")==="cancelled");
      let listing=cancelledPage();
      await l.getByRole("button",{name:"Cancelled",exact:true}).click();
      for (;;) {
        const body=await (await listing).json(), results=body.data;
        const index=results.findIndex(v=>v.id===bookingId);
        if(index>=0) {
          const row=l.getByRole("article").nth(index);
          assert.match(await row.innerText(),/Trial Booking Demo/);
          const detail=l.waitForResponse(r=>r.url().endsWith("/lessons/"+bookingId+"/"));
          await row.getByRole("link",{name:"Lesson details"}).click();
          assert.equal((await detail).status(),200);
          break;
        }
        assert.ok(body.meta.next,"Just-cancelled lesson must exist");
        listing=cancelledPage();await l.getByRole("button",{name:"Next",exact:true}).click();
      }
      await l.getByText("Lesson cancelled",{exact:true}).waitFor();
      assert.ok(!(await l.locator("body").innerText()).includes("Private local QA reason"));
      for (const [page, path, subject, zone] of [
        [l, learner, "Your English trial lesson was cancelled", "Asia/Kolkata"],
        [t, teacher, "Your new English trial lesson time is confirmed", "UTC"],
      ]) {
        await page.goto(origin+"/settings/notifications");
        const receipt=page.locator("details").filter({hasText:subject}).first();
        await receipt.locator("summary").click();
        await receipt.getByRole("link",{name:"Open My Lessons"}).waitFor();
        const label=(await receipt.innerText()).match(/^Timezone: (.+)$/m)?.[1].trim();
        assert.ok(label,"Receipt must display the recipient's timezone");
        const canonical=timeZone=>new Intl.DateTimeFormat("en",{timeZone}).resolvedOptions().timeZone;
        assert.equal(canonical(label),canonical(zone));
        assert.ok(!(await receipt.innerText()).includes("Private local QA reason"));
        assert.equal(await receipt.getByRole("link",{name:"Open My Lessons"}).getAttribute("href"),path);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await receipt.getByRole("link",{name:"Open My Lessons"}).click();
        await page.waitForURL(origin+path);
      }
    }finally{await browser.close();}
  });
}
