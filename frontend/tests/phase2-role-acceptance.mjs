import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const origin = "http://127.0.0.1:3522", admin = "http://127.0.0.1:8260";
const ids = JSON.parse(process.env.TCAREER_PHASE2_FIXTURES);
const evidence = process.env.TCAREER_EVIDENCE_DIR;
assert.ok(evidence?.startsWith("D:\\T-Career-Development\\evidence\\"));
const credentials = async alias => (await readFile(join(process.env.LOCALAPPDATA,
  "TCareer-Classroom-Private","role-integrity-phase2",alias+".txt"),"utf8")).trim().split(/\r?\n/);
const channels = ["chrome","msedge"];
let failures = 0;
for (const channel of channels) {
  const browser = await chromium.launch({channel});
  try {
    for (const alias of ["recruiter-phase2","lead-phase2","reviewer-phase2","learner-qa","records-phase2","instructor-qa-moveeducation"]) {
      const ctx = await browser.newContext({viewport:{width:1280,height:840}});
      try {
        const page = await ctx.newPage();
        await page.route(url => ![origin,admin].includes(url.origin), route=>route.abort());
        const [email,password] = await credentials(alias);
        if (alias === "records-phase2") {
          await page.goto(admin+"/admin/assessments/quizattempt/"+ids.grade+"/change/");
          await page.locator('input[name=username]').fill(email);
          await page.locator('input[name=password]').fill(password);
          await page.locator('input[type=submit]').click();
          await page.locator("#content h1").filter({hasText:/quiz attempt/i}).waitFor();
          assert.equal(await page.locator('[name="_save"],[name="score"],a.deletelink').count(),0);
        } else {
          const next = alias === "recruiter-phase2" ? "/recruiter/jobs?org="+ids.org :
            alias === "learner-qa" ? "/quiz/"+ids.course : alias === "instructor-qa-moveeducation" ?
            "/courses/demo-delivery-updates-english" : "/reviewer/queue";
          await page.goto(origin+"/login?next="+encodeURIComponent(next));
          await page.locator("#login-email").fill(email);
          await page.locator("#login-password").fill(password);
          const authenticated = page.waitForResponse(r=>r.url()===origin+"/api/v1/auth/login/" && r.request().method()==="POST");
          await page.getByRole("button",{name:"Sign in",exact:true}).click();
          const session = await (await authenticated).json();
          assert.equal(session.data.user.email,email);
          await page.waitForURL(u=>u.pathname===next.split("?")[0]);
          const post = (path,body)=>page.evaluate(async ({path,body,token})=>{
            const r=await fetch("/api/v1/"+path,{method:"POST",headers:{"Content-Type":"application/json",
              Authorization:"Bearer "+token},body:JSON.stringify(body)});
            return {status:r.status, streamed:r.headers.get("content-type")?.includes("text/event-stream"),
              done:r.ok && (await r.text()).includes('"done": true')};
          },{path,body,token:session.data.access});
          if (alias==="recruiter-phase2") {
            await page.getByRole("link",{name:"Create job"}).first().waitFor();
            await page.getByText("No jobs yet",{exact:true}).waitFor();
          } else if (alias==="lead-phase2") {
            await page.getByRole("heading",{name:"Review queue"}).waitFor();
            const response=await post("courses/reviewer/queue/",{target_type:"lesson",target_id:ids.lesson,reviewer_id:ids.reviewer});
            assert.equal(response.status,201);
          } else if (alias==="reviewer-phase2") {
            await page.locator('a[href*="/reviewer/questions/"]').first().click();
            await page.getByRole("heading",{name:"Question review"}).waitFor();
            await page.getByRole("button",{name:"Submit question review"}).click();
            await page.getByText("Question review submitted.").waitFor();
          } else {
            const learner = alias === "learner-qa";
            const result=await post("ai/ask/",{lesson_id:ids.lesson,question:"Explain the demo lesson."});
            assert.equal(result.status,learner?200:403);
            if(learner) {
              assert.ok(result.streamed && result.done);
              await page.getByText(/Previous attempts \(/).click();
              await page.getByRole("button",{name:/Review attempt .*0%/}).first().click();
              await page.getByText(/0 out of 1 correct/).waitFor();
            }
          }
        }
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await page.setViewportSize({width,height:840});
          await page.emulateMedia({colorScheme:theme});
          await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
          assert.ok(await page.locator("body").isVisible());
          await page.screenshot({path:join(evidence,[channel,alias,width,theme].join("-")+".png")});
          const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
          assert.ok(overflow<=1, "Horizontal overflow at "+width+": "+overflow);
        }
        console.log(channel,alias,"passed at three widths and in both themes");
      } catch(error) {
        failures++; console.error(channel,alias,"failed:",String(error.message).slice(0,350));
      } finally { await ctx.close(); }
    }
  } finally { await browser.close(); }
}
process.exitCode=failures?1:0;
