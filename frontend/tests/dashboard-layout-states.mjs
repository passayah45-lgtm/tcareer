import assert from "node:assert/strict";
import {chromium} from "playwright";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {localOrigin,previewOrigin} from "./local-origin.mjs";
const count=Number(process.argv[2]),accounts=JSON.parse(process.env.LAYOUT_ACCOUNTS);
const proxy=await localOrigin(previewOrigin("http://localhost:3471"),process.env.LAYOUT_API);
const folder="D:/T-Career-Development/classroom-qa-temp/dashboard-composition/states";
await mkdir(folder,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),errors=[];
try{
 for(const teacher of [false,true]){
  const role=teacher?"instructor":"student",root=teacher?"/instructor/language-teaching":"/language-learning";
  const ctx=await browser.newContext(),p=await ctx.newPage();p.on("pageerror",e=>errors.push(e.name));
  await p.goto(proxy.origin+"/login?next="+encodeURIComponent(root+"/dashboard"));
  await p.locator("[name=email]").fill(accounts[role][0]);await p.locator("[name=password]").fill(accounts[role][1]);
  const loaded=p.waitForResponse(r=>r.url().includes("/english/dashboard/")&&r.ok());
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  const d=(await(await loaded).json()).data;
  assert.equal(d.totals.upcoming,count);assert.equal(d.totals.reports,count===3?25:0);
  const summary=p.getByRole("navigation",{name:"Homework and feedback"});await summary.waitFor();
  assert.equal(await summary.getByRole("link").count(),2);
  const expected=count===3?25:0;
  assert.deepEqual((await summary.getByRole("link").last().locator("dd").allTextContents()).map(Number),teacher?[0,expected]:[expected,0]);
  assert.equal(await p.getByText("Historical assignment",{exact:true}).count(),0);
  assert.equal(await p.getByText("Historical feedback",{exact:true}).count(),0);
  assert.equal(Number(await summary.getByRole("link").first().locator("dd").last().textContent()),expected);
  const schedule=p.getByRole("region",{name:"Upcoming lessons"});
  await schedule.waitFor();
  if(!count)await schedule.getByText("No upcoming lessons.",{exact:true}).waitFor();
  else{
   assert.equal(await schedule.getByRole("link",{name:"Lesson details",exact:true}).getAttribute("href"),root+"/lessons/"+d.lesson.id);
   assert.equal(await schedule.getByRole("listitem").count(),count-1);
   assert.equal(await schedule.getByRole("link",{name:/Enter classroom|Rejoin classroom/}).count(),Number(d.lesson.classroom_open||d.lesson.entry_state==="open"));
  }
  if(!teacher){
   if(!count)await p.getByText("No unfinished courses or practice to resume.").waitFor();
   else await p.getByRole("link",{name:"Resume Practice topic 1"}).waitFor();
   assert.equal(await p.getByRole("link",{name:/^Resume Practice topic/}).count(),count);
  }
  if(count===3)await p.getByText("Conversation practice",{exact:true}).first().waitFor();
  else await p.getByText("No lessons in your history yet.").waitFor();
  for(const width of [1280,820,390]){
   await p.setViewportSize({width,height:850});
   for(const theme of ["light","dark"]){
    await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
    await p.evaluate(c=>document.documentElement.classList.toggle("dark",c==="dark"),theme);
    await p.evaluate(()=>document.fonts.ready);
    await p.evaluate(()=>Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{}))));
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    if(!count)assert.ok((await schedule.boundingBox()).height<176,"Empty schedule must stay compact");
    await p.screenshot({path:join(folder,role+"-"+count+"-"+width+"-"+theme+".jpg"),type:"jpeg",quality:72,fullPage:true,animations:"disabled"});
   }
  }
  if(!teacher&&count){
   const resume=p.getByRole("link",{name:"Resume Practice topic 1"}),dest=await resume.getAttribute("href");
   await resume.focus();await resume.press("Enter");await p.waitForURL(proxy.origin+dest);
  }else if(teacher){
   const link=p.getByRole("navigation",{name:"Manage teaching"}).getByRole("link",{name:"Manage availability"});
   await link.focus();await link.press("Enter");await p.waitForURL(proxy.origin+root+"/availability");
  }
  await ctx.close();
 }
 assert.deepEqual(errors,[]);
}finally{await browser.close();await proxy.close();}
