import { chromium } from "playwright";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { spawn } from "node:child_process";
import { setTimeout as wait } from "node:timers/promises";
import assert from "node:assert/strict";
import {localOrigin} from "./local-origin.mjs";

const out=process.env.TCAREER_EVIDENCE_DIR, before=process.argv[2]==="before";
assert(out && process.env.TCAREER_CORE_PREVIEW==="1");
const browser=await chromium.launch({channel:process.env.TCAREER_QA_BROWSER||"chrome"});
let host="http://127.0.0.1:3588",server,proxy;
const failures=[];
const english="/language-learning";
async function login(role,to){
  const [email,password]=(await readFile("D:/T-Career-Development/core-1214/private/"+role+".txt","utf8")).trim().split(/\r?\n/);
  const p=await browser.newPage({viewport:{width:1280,height:900}});
  p.setDefaultTimeout(18000);
  p.on("pageerror",e=>failures.push(e.name));
  p.on("response",r=>{if(r.status()>=500)failures.push(new URL(r.url()).pathname)});
  await p.goto(host+"/login?next="+encodeURIComponent(to));
  await p.locator("input[type=email]").fill(email);
  await p.locator("input[name=password]").fill(password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  await p.waitForURL(host+to);
  await p.waitForLoadState("networkidle");
  return p;
}
async function capture(p,id){
  await p.waitForLoadState("networkidle");
  for(const width of [1280,820,390]){
    await p.setViewportSize({width,height:900});
    for(const theme of ["light","dark"]){
      await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
      await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
      await p.evaluate(()=>document.fonts.ready);
      await p.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished)));
      const overflow=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
      if(!before)assert(overflow<=1,id+" overflow "+width+": "+overflow);
      await p.screenshot({fullPage:true,path:join(out,[id,width,theme].join("-")+".png")});
    }
  }
  console.log("checked",id);
  await p.setViewportSize({width:1280,height:900});
}
async function checkArea(p,area){
  const root=p.locator("#main-content");
  // A client-side login redirect can be network-idle before session hydration.
  await root.locator(area==="teachers"?"article":"h2").first().waitFor();
  const body=await root.innerText();
  assert.doesNotMatch(body,/NaN|undefined|Invalid Date|answer_key|estimated_cost/);
  if(area==="today"){
    assert.match(body,/Next in your English programme|Resume English practice/);
    assert.match(body,/My schedule/);
  }else if(area==="learning"){
    assert.match(body,/Provisional placement: A2/);
    assert.match(body,/Not assessed: listening, speaking, writing, pronunciation/);
    assert.match(body,/8 of 8 available/);
    assert.match(body,/4 of 4 available/);
    assert.match(body,/No verified connection intervals/);
  }else if(area==="career"){
    assert.match(body,/Practise professional communication/);
    assert.match(body,/Matches your English learning goal/);
    assert.match(body,/Interview preparation/);
    assert.match(body,/Open to work: Off/);
  }else{
    await p.setViewportSize({width:834,height:941});
    const first=await p.getByRole("article").first().boundingBox();
    assert(first && first.y < 500,"Teacher result below first-screen band at 834px: "+first?.y);
    await p.setViewportSize({width:1280,height:900});
    await p.getByText("Experience, ratings and availability",{exact:true}).click();
    const submit=async()=>{
      const loaded=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/teachers/")&&r.request().method()==="GET");
      await p.getByRole("button",{name:"Search teachers",exact:true}).click();
      const response=await loaded;
      assert.equal(response.status(),200);
      const payload=await response.json();
      return {count:payload.meta.count,results:payload.data};
    };
    await p.locator('[name="min_experience"]').selectOption("3");
    assert.equal((await submit()).count,0);
    await p.locator('[name="min_experience"]').selectOption("2");
    await p.locator('[name="timezone"]').selectOption("UTC");
    await p.locator('[name="availability"]').selectOption("week");
    const data=await submit();
    assert.equal(data.count,1);
    assert.equal(data.results[0].display_name,"Morgan");
    assert.doesNotMatch(JSON.stringify(data),/s3_key|reviewer|private_note|confidential_note/);
    await p.waitForLoadState("networkidle");
  }
}

async function checkPractice(p){
  await p.goto(host+"/dashboard?view=learning");
  await p.getByRole("link",{name:/Provisional placement: A2/}).click();
  await p.getByRole("heading",{name:"Practice at A2"}).waitFor();
  await p.locator('a[href*="category=listening"]').click();
  await p.getByText("QA: A change of meeting time",{exact:true}).first().waitFor();
  await p.getByRole("button",{name:"Open practice",exact:true}).click();
  await p.getByRole("button",{name:"Load listening audio"}).click();
  const audio=p.getByLabel("Listening exercise");
  await audio.waitFor();
  const seconds=await audio.evaluate(async a=>{
    a.muted=true;
    await a.play();
    await new Promise(resolve=>a.addEventListener("timeupdate",resolve,{once:true}));
    a.pause();
    return [a.duration,a.currentTime];
  });
  console.log("Synthetic audio duration/advanced",seconds);
  assert(seconds[0]>2 && seconds[1]>0);
  assert.equal(await p.getByText("Listening transcript").count(),0);
  await capture(p,"listening");
  await p.goto(host+english+"/plan",{waitUntil:"networkidle"});
  await p.getByText(/A2 everyday English/).first().waitFor({state:"attached"});
  assert.match(await p.locator("body").innerText(),/A2 everyday English/);
  await capture(p,"plan");
}

async function checkDesk(p,role){
  const nav=p.getByRole("navigation",{name:"Editorial sections"});
  await nav.waitFor();
  const labels=await nav.innerText();
  for(const [key,label] of Object.entries({author:"My contributions",reviewer:"Academic review",publisher:"Publication queue"}))
    assert.equal(labels.includes(label),role===key);
  const summary=p.getByText("Published coverage by level",{exact:true});
  await summary.focus();
  await p.keyboard.press("Enter");
  assert.match(await p.locator("body").innerText(),/Audio available: 1 of 1/);
  assert.match(await p.locator("body").innerText(),/Activities: 8/);
}
try{
  console.log(out);
  if(before){
    server=spawn("python",["-B","tools/local_preview/cd_dashboard.py","serve"],{cwd:"..",windowsHide:true,stdio:"ignore"});
    const api="http://127.0.0.1:8304";
    for(let i=0;i<55;i++){
      if(await fetch(api+"/api/v1/notifications/").then(r=>r.status===401).catch(()=>false))break;
      await wait(500);
    }
    proxy=await localOrigin("http://127.0.0.1:3587",api);
    host=proxy.origin;
  }
  const p=await login("student","/dashboard");
  for(const [area,destination] of [["today","/dashboard"],["learning","/dashboard?view=learning"],["career","/dashboard?view=career"],["teachers",english+"/teachers"]]){
    if(area!=="today")await p.goto(host+destination,{waitUntil:"networkidle"});
    if(!before)await checkArea(p,area);
    await capture(p,area);
  }
  if(!before)await checkPractice(p);
  await p.close();
  for(const role of before?["author"]:["author","reviewer","publisher"]){
    const page=await login(role,english+"/academic");
    console.log(role,await page.getByRole("heading").first().innerText());
    if(!before)await checkDesk(page,role);
    if(role==="author")await capture(page,"academic");
    await page.close();
  }
  const teacher=await login("instructor","/instructor/language-teaching/dashboard");
  await teacher.locator("#main-content h2").first().waitFor();
  await capture(teacher,"teacher");
  await teacher.close();
  assert.deepEqual(failures,[]);
}finally{await browser.close();await proxy?.close();server?.kill()}
