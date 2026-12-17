import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const before=process.argv.includes("--before"),origin=previewOrigin(before?"http://localhost:3495":"http://localhost:3499");
const proof=process.env.COURSE_PROOF_PAIR;
assert.match(proof,/^qa-suitecoursereader[a-z0-9]+$/);
const target="/courses/local-english-requests-qa-moveeduauto",title="Demo: English for everyday requests";
const browser=await chromium.launch({channel:"chrome"});
const page=()=>browser.newPage({viewport:{width:1280,height:850}});
const go=(p,path)=>p.goto(origin+path);
const button=(p,name)=>p.getByRole("button",{name,exact:true});
const link=(p,name)=>p.getByRole("link",{name,exact:true});
async function login(p,role,path){
 const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+proof+".json"),"utf8"));
 await go(p,"/login?next="+encodeURIComponent(path));await p.getByLabel("Email address",{exact:true}).fill(account.email);
 await p.locator('[name=password]').fill(account.password);await button(p,"Sign in").click();await p.waitForURL(origin+path);
}
async function capture(p,tag){
 for(const width of [1280,820,390])for(const theme of ["light","dark"]){
  await p.setViewportSize({width,height:850});await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
  await p.evaluate(t=>{document.documentElement.classList.toggle("dark",t==="dark");window.scrollTo(0,0)},theme);
  await p.evaluate(()=>document.fonts.ready);assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),tag+" overflow "+width);
  await p.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,[before?"before":"after",tag,width,theme].join("-")+".png"),fullPage:true});
 }
}
try{
 const visitor=await page();await go(visitor,"/courses");
 if(before){await link(visitor,"Try again").waitFor();await capture(visitor,"catalogue");
  await go(visitor,target);await link(visitor,"Try again").waitFor();await capture(visitor,"course");
 }else{
  await visitor.locator('a[href="'+target+'"]').waitFor();await capture(visitor,"catalogue");
  await visitor.getByLabel("Search courses",{exact:true}).fill("everyday requests");await button(visitor,"Search").click();
  await link(visitor,"Beginner").click();assert.equal(new URL(visitor.url()).searchParams.get("search"),"everyday requests");
  assert.equal(await visitor.locator('a[href="'+target+'"]').count(),1);
  await visitor.locator('a[href="'+target+'"]').click();await visitor.getByRole("heading",{name:title,level:1,exact:true}).waitFor();await capture(visitor,"course");
  await button(visitor,"Enroll for free").click();await visitor.waitForURL(/\/login\?next=/);
  await go(visitor,"/courses?search=nonexistent-batch-six-course");await visitor.getByText(/No courses match/).waitFor();
  await go(visitor,"/courses/no-such-batch-six-course");await visitor.getByText(/couldn't find the course/).waitFor();
 }
 const teacher=await page();await login(teacher,"instructor","/instructor/language-teaching/dashboard");
 if(before)await go(teacher,"/language-learning/curriculum");else await link(teacher,"Curriculum library").click();
 async function openCurriculum(p){
  await p.getByLabel("Material type").selectOption("curriculum");await p.getByLabel("CEFR level").selectOption("A1");
  await button(p,"Search").click();await p.getByRole("button",{name:/Pilot demo: A1 everyday English/i}).click();
  await p.getByRole("heading",{name:"Pilot demo: A1 everyday English",exact:true}).waitFor();
 }
 await openCurriculum(teacher);await capture(teacher,"teacher-reader");
 assert.equal(await teacher.getByRole("progressbar").count(),0);
 if(!before){await button(teacher,"Preview material").first().click();await button(teacher,"Back to curriculum").waitFor();
  await capture(teacher,"teacher-material");await button(teacher,"Copy preparation prompt").focus();await teacher.keyboard.press("Enter");
  await teacher.getByText("Copied for your private lesson preparation.").waitFor();
  await link(teacher,"Lesson preparation").click();await teacher.waitForURL("**/instructor/language-teaching/preparation");
 }
 const l=await page();await login(l,"student","/language-learning/courses");
 await l.locator('a[href="'+target+'"]').waitFor();await capture(l,"english-courses");
 if(!before){
  assert.equal(await l.getByText(title,{exact:true}).count(),2);await l.getByText("Personal review edition").waitFor();
  await l.getByText("Practice test edition").waitFor();assert.equal(await l.locator('a[href="'+target+'"]').count(),1);
  await l.locator('a[href="'+target+'"]').click();
  const enrolled=l.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/enroll/")&&r.status()===201);
  await button(l,"Enroll for free").click();await enrolled;await l.waitForURL("**/learn/**");
  await l.getByText(/Could you tell me where the station is/).waitFor();const lesson=l.url();
  await go(l,"/language-learning/continue");await l.getByRole("link",{name:"Resume Asking for directions"}).click();await l.waitForURL(lesson);
  await capture(l,"enrolled-lesson");const done=l.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/complete/")&&r.ok());
  await button(l,"Mark lesson complete").click();await done;await l.getByText("Lesson progress saved.").waitFor();await l.getByText("100%",{exact:true}).waitFor();
  await link(l,"Course details").click();await l.waitForURL(origin+target);await l.getByText("Course completed",{exact:true}).waitFor();
  await go(l,"/language-learning/continue");await l.getByRole("heading",{name:"Continue learning"}).waitFor();await l.getByText(/No unfinished learning yet/).waitFor();
 }
 await go(l,"/language-learning/curriculum");await openCurriculum(l);await l.getByRole("progressbar").waitFor();
 assert.equal(await button(l,"Copy preparation prompt").count(),0);await capture(l,"learner-reader");
 console.log(before?"Observed both reported failures and retained role comparisons.":"Passed visitor discovery, free enrollment, progress, resume, return, distinct QA editions, teacher resource inspection and learner isolation.",process.env.TCAREER_EVIDENCE_DIR);
}finally{await browser.close()}
