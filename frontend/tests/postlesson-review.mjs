import assert from "node:assert/strict";
import {mkdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const [id, size="1280",pair="qa-canvasowner"]=process.argv.slice(2),width=Number(size),origin="http://localhost:3457";
const live=pair!=="qa-canvasowner";
assert.ok(!live||/^qa-movesuite[0-9a-f]{8}g1280$/.test(pair));
assert.match(id,/^[\da-f-]{36}$/);
assert.ok([390,820,1280].includes(width));
const measurements={};
const evidence=process.env.TCAREER_EVIDENCE_DIR?join(process.env.TCAREER_EVIDENCE_DIR,"display"):null;if(evidence)await mkdir(evidence,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),accounts=[];
const route=role=>origin+(role==="instructor"?"/instructor/language-teaching":"/language-learning")+"/lessons/"+id+"/materials";
async function login(role){
  const ctx=await browser.newContext({viewport:{width,height:850},hasTouch:width<500,isMobile:width<500});
  const page=await ctx.newPage();page.on("requestfinished",r=>{const path=new URL(r.url()).pathname;if(!path.includes(id))return;const key=r.method()+" "+(path.includes("/feedback/")?"feedback":path.includes("/homework/")?"homework":path.includes("/materials")?"materials":"lesson");const op=r.method()==="POST"&&r.headers()["content-type"]?.includes("application/json")?r.postDataJSON()?.action:"";const ms=r.timing().responseEnd;if(ms>=0)(measurements[key+(op?" "+op:"")]??=[]).push(Math.round(ms));});page.on("response",r=>{if(r.status()>=400)console.log("HTTP",role,r.status(),new URL(r.url()).pathname.split("/").slice(-2,-1)[0]);});
  const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json")));
  const dest=route(role);
  await page.goto(origin+"/login?next="+encodeURIComponent(new URL(dest).pathname));
  await page.locator("[name=email]").fill(creds.email);await page.locator("[name=password]").fill(creds.password);
  const auth=page.waitForResponse(r=>r.url().endsWith("/auth/login/")&&r.request().method()==="POST");
  await page.getByRole("button",{name:"Sign in",exact:true}).click();const user=(await(await auth).json()).data.user;
  assert.equal(user.role,role);accounts.push(user.id);await page.waitForURL(dest);return page;
}
const click=(root,name)=>root.getByRole("button",{name,exact:true}).click();
const visible=(root,text)=>root.getByText(text,{exact:true}).first().waitFor();
const field=(root,name,text)=>root.getByRole("textbox",{name,exact:true}).fill(text);
async function addition(f,type,skill){
 await click(f,"Add Feedback");await f.getByLabel("Feedback type").selectOption(type);
 if(skill)await f.getByLabel("Skill",{exact:true}).selectOption(skill);
 await click(f,"Use this type");
}
async function section(page,role,key){const dest=route(role)+"#"+key;if(page.url()===dest)await page.reload();else await page.goto(dest);return page.locator("#"+key);}
try{
 const t=await login("instructor"),l=await login("student");assert.notEqual(...accounts);
 let f=await section(t,"instructor","feedback");
 await click(f,"Add personalized feedback");
 await addition(f,"topic");await field(f,"Lesson topic","QA: daily routines");await addition(f,"summary");await field(f,"Lesson summary","Simulated lesson: clear explanations of daily routines.");
 await click(f,"Save draft");await visible(f,"Draft saved.");
 let lf=await section(l,"student","feedback");await visible(lf,"No teacher feedback has been published for this lesson yet.");
 await f.getByLabel("Speaking",{exact:true}).selectOption("Developing");
 await addition(f,"explanation","speaking");await field(f,"Speaking explanation","Simulated oral practice with complete sentences.");
 for(const [kind,values] of [
   ["corrections",{"Original sentence":"She read every day.","Corrected sentence":"She reads every day.","Explanation":"Use the third-person singular in the present simple."}],
   ["words",{"Word or expression":"routine","Meaning":"A regular series of actions.","Example sentence":"My morning routine starts at seven."}]]){
   await addition(f,kind);for(const [k,v] of Object.entries(values))await field(f,k+" (required to publish)",v);
 }
 await addition(f,"resource");await f.getByLabel("Practice resource").selectOption("Teaching pages and notes");
 if(evidence&&width===1280)await t.screenshot({path:join(evidence,"feedback-editor.png")});
 await click(f,"Preview report");await visible(f,"Learner preview");await click(f,"Publish report");await visible(f,"Report published.");
 lf=await section(l,"student","feedback");await visible(lf,"Simulated lesson: clear explanations of daily routines.");
 await click(f,"Edit report");await field(f,"Lesson summary","Simulated lesson: confident use of daily routines; practise third-person verbs.");await click(f,"Preview report");await click(f,"Publish update");await visible(f,"Report updated.");
 let ht=await section(t,"instructor","homework");
 const titles=["QA: daily routines revision","QA: unfinished practice","QA: ready for review"];
 async function assign(title){
   const start=performance.now();await click(ht,"New assignment");await ht.getByLabel("Reuse classroom activity").waitFor();console.log("Homework editor ms",Math.round(performance.now()-start));
   if(!live&&title===titles[0]){for(const category of ["writing","vocabulary","reading","quiz","speaking","general","grammar"]){await ht.getByLabel("Assignment type").selectOption(category);const titleField=ht.locator("input[name=title]");assert.ok(await titleField.evaluate(e=>parseFloat(getComputedStyle(e).borderLeftWidth)>=1&&e.clientWidth>100));}assert.equal(await ht.getByLabel("Answer release").isVisible(),false);if(evidence){await ht.locator("[data-homework-editor]").evaluate(e=>window.scrollBy(0,e.getBoundingClientRect().top-110));await t.screenshot({path:join(evidence,width+"-homework-editor.png")});}}
   await ht.getByLabel("Reuse classroom activity").selectOption({label:live?"Two ways to practise grammar":"QA: present simple"});
   await ht.locator("input[name=title]").fill(title);await field(ht,"Teacher guidance","Use a daily routine you know.");
   await ht.getByLabel("Deadline (UTC, optional)").fill(new Date(Date.now()+7*86400000).toISOString().slice(0,16));
   if(!live){await ht.locator("summary").filter({hasText:"Supporting resources"}).click();await ht.getByRole("checkbox").first().check();}
   await click(ht,"Assign homework");await visible(ht,"Homework assigned.");
 }
 for(const title of titles)await assign(title);
 async function select(page,role,title){
  const root=await section(page,role,"homework");await root.getByRole("navigation",{name:"Lesson homework assignments"}).getByRole("button",{name:new RegExp(title+" ·")}).click();
  await root.locator("section[aria-label='Homework assignment'] > h3").filter({hasText:title}).waitFor();return root;
 }
 async function work(index,op,answer){
   const root=await select(l,"student",titles[index]);
   if(live){
     await root.getByRole("radio",{name:answer==="reads"?"Does":"Do",exact:true}).check();
     for(const name of ["Write","Read"])await root.getByRole("checkbox",{name,exact:true}).check();
   }else await field(root,"Your answer",answer);
   if(index===2){await root.getByLabel("Choose lesson files").setInputFiles({name:"QA-practice.txt",mimeType:"text/plain",buffer:Buffer.from("Simulated practice sentence.")});await visible(root,"Ready to send");}
   await click(root,op);await visible(root,op==="Submit homework"?"Homework submitted.":"Unfinished work saved.");return root;
 }
 await work(1,"Save unfinished work","read");const draft=await select(l,"student",titles[1]);
 if(live)assert.ok(await draft.getByRole("radio",{name:"Do",exact:true}).isChecked());
 else assert.equal(await draft.getByRole("textbox",{name:"Your answer",exact:true}).inputValue(),"read");
 await work(2,"Submit homework","reads");await work(0,"Submit homework","read");
 ht=await select(t,"instructor",titles[0]);await field(ht,"Homework feedback","Private QA review text.");await click(ht,"Save private review");await visible(ht,"Private review saved.");
 let hl=await select(l,"student",titles[0]);assert.equal(await hl.getByText("Private QA review text.",{exact:true}).count(),0);
 await field(ht,"Homework feedback","Please check the verb ending.");await click(ht,"Request revision");await visible(ht,"Revision requested.");
 await work(0,"Submit homework","reads");ht=await select(t,"instructor",titles[0]);await field(ht,"Homework feedback","The revised verb agrees with the subject.");await click(ht,"Release feedback");await visible(ht,"Feedback released.");
 hl=await select(l,"student",titles[0]);await visible(hl,"The revised verb agrees with the subject.");await visible(hl,"Please check the verb ending.");
 assert.ok(await hl.getByRole("heading",{name:/Revised submission/}).isVisible());assert.ok(await l.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 if(live){
   await l.getByRole("link",{name:"Activities and results",exact:true}).click();
   const archive=l.getByRole("region",{name:"Saved activities"});
   await archive.getByRole("button",{name:/Two ways to practise grammar.*Ended/}).click();
   await visible(archive,"Incorrect (0 / 1)");await visible(archive,"Correct (1 / 1)");
   await archive.getByText(/Score: 1 \/ 2/).waitFor();
 }
 console.log("PASS",width,"Chrome: distinct participants, private draft, report preview/publication/update, feedback, activity reuse, saved work, submission, confidential review, revision, release, immutable history and responsive archive.");
 console.log("Local request timing ranges (ms)",Object.fromEntries(Object.entries(measurements).map(([key,v])=>[key,[Math.min(...v),Math.max(...v),v.length]])));
}finally{await browser.close();}
