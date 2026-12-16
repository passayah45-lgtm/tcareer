// The automation pair is distinct from the owner's acceptance accounts.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const host=process.env.TCAREER_WORKSPACE_REVIEW==="1"?"http://localhost:3467":"http://localhost:3457",root="/language-learning",pair="qa-moveeduauto";
const browser=await chromium.launch({channel:"chrome"});
const errors=[];
async function session(role,path){
 const p=await browser.newPage();p.on("pageerror",e=>errors.push(e.name));
 const cred=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json"),"utf8"));
 await p.goto(host+"/login?next="+encodeURIComponent(path));
 await p.locator("[name=email]").fill(cred.email);await p.locator("[name=password]").fill(cred.password);
 await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(host+path);
 return p;
}
try{
 const l=await session("student",root+"/practice"),t=await session("instructor","/instructor/language-teaching/reviews"),m=await session("moderator","/review/english-teacher-ratings");
 for(const width of [1280,820,390]){
  for(const p of [l,t,m])await p.setViewportSize({width,height:850});
  await l.goto(host+root+"/courses");const course=l.locator("a[href='/courses/local-english-requests-"+pair+"']");
  await course.click();await l.getByRole("heading",{name:"Demo: English for everyday requests"}).first().waitFor();
  await l.getByRole("button",{name:/^(Enroll for free|Continue learning)$/}).first().click();
  await l.waitForURL("**/learn/local-english-requests-"+pair+"/*");
  await l.getByText("Asking for directions",{exact:true}).first().waitFor();
  await l.goto(host+root+"/practice");await l.getByLabel("Category").selectOption("grammar");
  const resources=l.locator("article").filter({has:l.getByRole("heading",{name:"Demo: A polite request",exact:true})});
  // The separately seeded course and practice examples are both visible only on this QA database.
  await resources.first().getByRole("button",{name:"Open practice"}).click();
  await l.getByRole("textbox",{name:"Could you __ me the way?"}).fill("show");await l.getByRole("button",{name:"Save draft"}).click();
  await l.getByText("Draft saved.",{exact:true}).waitFor();const attempt=l.url();
  await l.goto(host+root+"/continue");await l.locator('a[href="'+new URL(attempt).pathname+'"]').click();
  assert.equal(await l.getByRole("textbox",{name:"Could you __ me the way?"}).inputValue(),"show");
  await l.getByRole("button",{name:"Finish practice"}).click();await l.getByText("1 of 1 objective answers correct.",{exact:true}).waitFor();
  await l.goto(host+root+"/practice/history");await l.locator('a[href="'+new URL(attempt).pathname+'"]').waitFor();
  await l.goto(host+root+"/plan");await l.getByLabel("Grammar",{exact:true}).check();
  await l.getByRole("button",{name:"Save priorities"}).click();await l.getByText("Learning plan updated.",{exact:true}).waitFor();
  await l.goto(host+root+"/reviews");await l.getByRole("heading",{name:"Review your teacher"}).waitFor();
  try{await l.getByRole("combobox",{name:/^Rating/}).selectOption("4")}catch(e){console.error("QA review page:",await l.locator("section").last().innerText());throw e}
  const message="Automation demo review "+width;await l.getByLabel("Your review (optional)").fill(message);
  await l.getByRole("button",{name:"Submit for moderation"}).click();await l.getByText("Submitted for moderation.",{exact:true}).waitFor();
  await m.reload();let row=m.locator("article").filter({has:m.getByText(message,{exact:true})}).first();
  await row.getByLabel("Private reason").fill("Local QA moderation.");await row.getByRole("button",{name:"Submit decision"}).click();
  await row.getByText("Received.",{exact:true}).waitFor();
  await t.reload();row=t.locator("article").filter({has:t.getByText(message,{exact:true})});
  await row.getByLabel("Public response (subject to moderation)").fill("Thank you for your feedback.");
  await row.getByRole("button",{name:"Submit response"}).click();await row.getByText("Received.",{exact:true}).waitFor();
  for(const p of [l,m,t])assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  console.log(width,"course, practice, resume, result, plan, private review, moderation and response passed.");
 }
 assert.deepEqual(errors,[]);
}finally{await browser.close()}
