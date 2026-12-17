import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const before=process.argv.includes("--before"), origin=previewOrigin(before?"http://localhost:3499":"http://localhost:3501");
const target="/courses/local-english-requests-qa-moveeduauto";
const browser=await chromium.launch({channel:"chrome"});
try {
 const page=await browser.newPage({viewport:{width:1280,height:850}});
 page.on("response",r=>{const path=new URL(r.url()).pathname;if((path.includes("/auth/")||path.includes("/ai/learning/"))&&r.status()>=400)console.warn("QA response",path,r.status());});
 const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suitecoursereadertwo.json"),"utf8"));
 await page.goto(origin+"/login?next="+encodeURIComponent(target));await page.getByLabel("Email address",{exact:true}).fill(account.email);
 await page.locator('[name=password]').fill(account.password);await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(origin+target);
 async function capture(surface){
  for(const width of [1280,820,390])for(const theme of ["light","dark"]){
   await page.setViewportSize({width,height:820});await page.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   await page.evaluate(()=>document.fonts.ready);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),surface+" overflow "+width);
   await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,[before?"before":"after",surface,width,theme].join("-")+".png"),fullPage:true});
  }
 }
 await page.getByText("Course completed",{exact:true}).waitFor();await capture("detail");
 if(!before){
  await page.getByRole("link",{name:/Asking for directions.*Completed/}).waitFor();
  await page.getByRole("link",{name:"Review course",exact:true}).click();
  await page.getByRole("heading",{name:"Asking for directions"}).waitFor();
  await page.getByText("1 of 1 lesson completed").waitFor();await capture("player");
  await page.getByRole("button",{name:"Ask AI tutor"}).click();
  const input=page.getByLabel("Question about this lesson");
  await input.fill("Explain a polite request.");
  await page.route("**/ai/learning/course-tutor/",r=>r.abort(),{times:1});
  await page.getByRole("button",{name:"Send",exact:true}).click();
  await page.getByText("The tutor is unavailable right now.",{exact:false}).waitFor();
  assert.equal(await input.inputValue(),"Explain a polite request.");
  await page.getByRole("button",{name:"Send",exact:true}).click();
  await page.getByText(/Mock AI response/).waitFor();
  await page.getByRole("link",{name:"AI study tools"}).click();
 } else {await page.goto(origin+"/ai/learning");}
 await page.getByRole("heading",{name:"AI Learning Tutor",exact:true}).waitFor();
 if(!before){
  await page.getByRole("option",{name:"Asking for directions"}).first().waitFor({state:"attached"});
  assert.match(await page.getByLabel("Lesson (optional)").locator("option:checked").textContent(),/Asking for directions/);
  assert.equal(await page.getByText("AI cost",{exact:true}).count(),0);
 }
 await capture("ai");
 if(!before){
  await page.getByRole("link",{name:/Lessons completed/}).click();await page.getByText("Asking for directions").first().waitFor();await capture("records");
  const restored=page.waitForResponse(r=>r.url().endsWith("/auth/token/refresh/") && r.ok());await page.goto(origin+"/tracks");await restored;await page.getByText(/Career tracks are being set up/).waitFor();
 }
 await page.goto(origin+"/ai/learning/plans");await page.getByRole("button",{name:"Generate plan"}).waitFor();
 if(!before){await page.getByRole("button",{name:"Generate plan"}).click();await page.getByRole("heading",{name:"Recommended lessons"}).waitFor();await page.getByText(/Simulated plan preview/).waitFor();}
 await capture("plans");
 if(!before){
  await page.getByRole("link",{name:"Plan history",exact:true}).click();
  await page.getByText("Review plan",{exact:true}).first().click();
  await page.getByRole("link",{name:"Learning tutor",exact:true}).click();
  await page.getByRole("link",{name:/Tutor sessions/i}).click();
  await page.getByText("Read response",{exact:true}).first().click();
  await page.getByText(/Mock AI response/).first().waitFor();
  await page.getByRole("link",{name:"Learning tutor",exact:true}).click();
  await page.getByRole("link",{name:/Quiz average/i}).click();
  await page.getByRole("heading",{name:"Quiz results"}).waitFor();
  await page.getByText("No quiz results yet.",{exact:true}).waitFor();
 }
 console.log(before?"Before evidence":"After verification",process.env.TCAREER_EVIDENCE_DIR);
}finally{await browser.close();}
