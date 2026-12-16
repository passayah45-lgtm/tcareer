import assert from "node:assert/strict";
import {mkdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const origin="http://localhost:3467",before=process.argv[2]==="before";
const out="D:/T-Career-Development/classroom-qa-temp/dashboard-summaries";
await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
try{
 const page=await browser.newPage();
 await page.route("**/ai/learning/study-plan/",route=>route.abort()); // Never call a provider in a presentation test.
 const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-canvasowner.json"),"utf8"));
 await page.goto(origin+"/login?next=/ai/learning/plans");
 await page.locator("[name=email]").fill(creds.email);
 await page.locator("[name=password]").fill(creds.password);
 await page.getByRole("button",{name:"Sign in",exact:true}).click();
 await page.waitForURL(origin+"/ai/learning/plans");
 if(!before){
  let release,received;
  const pending=new Promise(resolve=>{release=resolve}),arrived=new Promise(resolve=>{received=resolve});
  await page.route("**/auth/me/",async route=>{received();await pending;await route.continue()},{times:1});
  await page.reload();
  try{await arrived;assert.ok(await page.getByLabel(/Study time/).isDisabled(),"Do not accept edits during identity restoration");}
  finally{release()}
  await page.getByLabel(/Study time/).fill("45");
  assert.equal(await page.getByLabel(/Study time/).inputValue(),"45");
 }
 const cases=[["/ai/learning/plans","AI Study Plans"],["/jobs","Jobs"],["/ai/career/goals","Career Goals"],["/ai/learning","AI Learning"],["/recruit","Recruit"],["/register","Create your account"]];
 for(const [url] of before?cases.slice(0,1):cases){
  await page.goto(origin+url);
  for(const width of [1280,820,390]){
   await page.setViewportSize({width,height:900});
   const main=url==="/register"?page.locator("form").last():page.locator("main").last();
   const fields=main.locator("input:visible,textarea:visible,select:visible");
   await fields.first().waitFor();assert.ok(await fields.count()>=(url==="/ai/career/goals"?1:4));
   const names=await fields.evaluateAll(nodes=>nodes.map(n=>Array.from(n.labels||[]).map(l=>l.innerText.trim()).join(" ")));
   if(before)assert.ok(names.filter(s=>!s).length>=4);
   else {
    assert.equal(new URL(page.url()).pathname,url);
    assert.ok(names.every(Boolean),url+" has unlabelled fields");
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),url+" overflows");
    if(url==="/ai/learning/plans"){
     const minutes=page.getByLabel(/Study time/);
     assert.equal(await minutes.inputValue(),"60");await minutes.fill("9");await page.getByRole("button",{name:"Generate plan"}).click();
     try { await page.getByRole("alert").filter({hasText:"10"}).waitFor({timeout:5000}); } catch(e) { console.log("Validation diagnostic:",width,new URL(page.url()).pathname,await minutes.inputValue(),await page.locator("form").last().innerText()); throw e; }await minutes.fill("60");
     assert.ok(await page.getByLabel(/deadline/i).isVisible());
    }
   }
   await page.screenshot({path:join(out,(before?"before-":"after-")+url.slice(1).replaceAll("/","-")+"-"+width+".png")});
   if(!before&&url==="/ai/learning/plans"){
    await page.emulateMedia({colorScheme:"dark"});await page.evaluate(()=>document.documentElement.classList.add("dark"));
    await page.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished)));
    const contrast=await page.getByRole("link",{name:"Plan history"}).evaluate(el=>{
     const rgb=color=>color.match(/[\d.]+/g).slice(0,3).map(Number);
     const lum=color=>rgb(color).map(v=>v/255).map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[0.2126,0.7152,0.0722][i],0);
     const fg=lum(getComputedStyle(el).color), bg=lum(getComputedStyle(el.closest("main")).backgroundColor);
     return (Math.max(fg,bg)+0.05)/(Math.min(fg,bg)+0.05);
    });
    assert.ok(contrast>=4.5,"Dark History link contrast "+contrast);
    await page.screenshot({path:join(out,"after-plans-dark-"+width+".png")});
    await page.evaluate(()=>document.documentElement.classList.remove("dark"));await page.emulateMedia({colorScheme:"light"});
   }
   console.log(before?"BEFORE":"AFTER",url,width,names.length,"visible controls",names.filter(Boolean).length,"associated labels");
  }
 }
 if(!before){
  const teacher=await browser.newPage();
  const auth=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","instructor-qa-canvasowner.json"),"utf8"));
  await teacher.goto(origin+"/login?next=/instructor/courses/new");await teacher.locator("[name=email]").fill(auth.email);await teacher.locator("[name=password]").fill(auth.password);
  await teacher.getByRole("button",{name:"Sign in",exact:true}).click();await teacher.waitForURL(origin+"/instructor/courses/new");
  for(const width of [1280,820,390]){
   await teacher.setViewportSize({width,height:900});
   assert.ok(await teacher.getByLabel("Course title",{exact:false}).isVisible());
   const form=teacher.locator("form").filter({has:teacher.getByLabel(/Course title/)});
   assert.equal(await form.locator("input,textarea,select").count(),5);
   assert.ok(await form.locator("input,textarea,select").evaluateAll(nodes=>nodes.every(n=>n.labels?.length&&n.labels[0].innerText.trim())));
   await form.locator('label[for="title"]').click();assert.ok(await teacher.getByLabel(/Course title/).evaluate(el=>el===document.activeElement));
   await teacher.screenshot({path:join(out,"after-course-authoring-"+width+".png")});
   console.log("AFTER teacher course authoring",width,"5 labelled controls and label-click focus");
  }
  await page.goto(origin+"/ai/learning/plans");
  const submit=page.getByRole("button",{name:"Generate plan",exact:true});
  let release;
  const pending=new Promise(resolve=>{release=resolve});
  const request=page.waitForRequest(req=>new URL(req.url()).pathname.endsWith("/ai/learning/study-plan/"));
  await page.route("**/ai/learning/study-plan/",async route=>{await pending;await route.abort()});
  await page.getByLabel(/Study time/).fill("45");await submit.click();const req=await request;
  try {
   assert.equal(req.postDataJSON().available_minutes_per_day,45);assert.ok(!("deadline" in req.postDataJSON()));
   assert.ok(await page.getByRole("button",{name:"Generating plan..."}).isDisabled());
  } finally {release()}
  await page.getByRole("alert").filter({hasText:"try again"}).waitFor();
  assert.equal(await page.getByLabel(/Study time/).inputValue(),"45");
  // The existing backend integration suite tests durable generation. Isolate the
  // successful renderer here to avoid creating plans in the personal account.
  await page.route("**/ai/learning/study-plan/",route=>route.fulfill({status:201,contentType:"application/json",body:JSON.stringify({data:{id:"fixture",title:"Demo reading plan",milestones:[{title:"Read a short passage"}],plan:{},confidence_score:0,estimated_cost:0}})}));
  await submit.click();await page.getByRole("heading",{name:"Demo reading plan"}).waitFor();await page.getByText("Read a short passage",{exact:true}).waitFor();
  await page.getByRole("link",{name:"Plan history"}).click();await page.waitForURL(origin+"/ai/learning/history");
  console.log("Provider-blocked request: numeric payload, optional deadline, pending state, recovery and history navigation verified.");
 }
}finally{await browser.close()}
