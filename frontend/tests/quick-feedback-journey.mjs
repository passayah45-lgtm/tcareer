import assert from "node:assert/strict";
import {chromium} from "playwright";
import {join} from "node:path";
import {mkdir} from "node:fs/promises";
import {localOrigin,previewOrigin} from "./local-origin.mjs";
const [widthRaw,id]=process.argv.slice(2),width=Number(widthRaw),accounts=JSON.parse(process.env.FEEDBACK_ACCOUNTS);
const target=previewOrigin("http://localhost:3473");
const proxy=process.env.BATCH6_CLOCK_PAIR?{origin:target,close:async()=>{}}:await localOrigin(target,process.env.FEEDBACK_API);
if(process.env.BATCH6_CLOCK_PAIR)assert.match(process.env.BATCH6_CLOCK_PAIR,/^qa-suite[0-9a-f]{8}clock$/);
const browser=await chromium.launch({channel:"chrome"}),out=join(process.env.TEMP,"quick-feedback","journey");
await mkdir(out,{recursive:true});
const paths={instructor:"/instructor/language-teaching",student:"/language-learning"};
async function login(role){
 const p=await browser.newPage({viewport:{width,height:850},hasTouch:width===390});
 const path=paths[role]+"/lessons/"+id+"/materials";
 await p.goto(proxy.origin+"/login?next="+encodeURIComponent(path));
 await p.locator("[name=email]").fill(accounts[role][0]);await p.locator("[name=password]").fill(accounts[role][1]);
 await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(proxy.origin+path);
 await p.getByRole("heading",{name:"Automatic lesson report"}).waitFor();return p;
}
const btn=(p,n)=>p.getByRole("button",{name:n,exact:true});
async function add(f,k){await btn(f,"Add Feedback").click();await f.getByLabel("Feedback type").selectOption(k);await btn(f,"Use this type").click();}
async function pictures(p,el,name){
 for(const theme of ["light","dark"]){
  await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await el.screenshot({path:join(out,name+"-"+width+"-"+theme+".png")});
 }
}
try{
 const t=await login("instructor"),l=await login("student"),f=t.locator("#feedback"),lf=l.locator("#feedback");
 for(const p of [t,l])await p.getByText("Teacher feedback",{exact:true}).click();
 await btn(f,"Add personalized feedback").click();assert.equal(await f.locator("textarea").count(),0);
 assert.deepEqual(await f.locator("select").evaluateAll(els=>els.map(e=>e.value)),Array(7).fill("Not assessed"));
 await pictures(t,f,"teacher");
 await f.getByLabel("Speaking",{exact:true}).selectOption("Developing");
 await add(f,"feedback");await f.getByLabel("Suggested wording (optional)").selectOption("Needs more speaking practice.");
 await f.getByLabel("General feedback (Optional)",{exact:true}).fill("Practise asking for directions.");
 await add(f,"topic");await f.getByLabel("Lesson topic (Optional)",{exact:true}).fill("Not for publication");
 await btn(f,"Remove Lesson topic").click();
 for(const [k,values] of [["words",["commute","Regular travel","I commute by train."]],["corrections",["She walk","She walks","Third-person singular."]]]){
   await add(f,k);
   const row=f.getByRole("group",{name:k==="words"?"Vocabulary entry 1":"Grammar correction 1",exact:true});
   for(const [i,v] of values.entries())await row.getByRole("textbox").nth(i).fill(v);
 }
 await btn(f,"Save draft").click();await f.getByText("Draft saved.",{exact:true}).waitFor();
 await lf.getByText("No teacher feedback has been published for this lesson yet.").waitFor();
 await t.goto(t.url().split("#")[0]+"#feedback");await t.reload();await btn(f,"Continue private draft").click();
 assert.equal(await f.getByLabel("General feedback (Optional)",{exact:true}).inputValue(),"Practise asking for directions.");
 assert.equal(await f.getByLabel("Speaking",{exact:true}).inputValue(),"Developing");
 await btn(f,"Preview report").click();await f.getByText("Learner preview",{exact:true}).waitFor();
 assert.equal(await f.getByText("Not for publication",{exact:true}).count(),0);
 await btn(f,"Publish report").click();await f.getByText("Report published.",{exact:true}).waitFor();
 async function openPublication(){
   await l.goto(proxy.origin+paths.student+"/dashboard");
   const card=l.getByRole("navigation",{name:"Homework and feedback"}).getByRole("link",{name:/Lesson Feedback/});
   await card.waitFor();assert.deepEqual(await card.locator("dd").allTextContents(),["1","0"]);
   await card.click();
   const open=l.getByRole("link",{name:"Open published feedback",exact:true});await open.waitFor();
   const receipt=l.waitForResponse(r=>r.url().endsWith("/viewed/")&&r.request().method()==="POST"&&r.ok());
   await open.click();await receipt;
 }
 await openPublication();await lf.getByText("Developing",{exact:true}).waitFor();
 for(const s of ["Practise asking for directions.","commute","She walks"])await lf.getByText(s,{exact:true}).waitFor();
 assert.equal(await lf.getByText("Not assessed",{exact:true}).count(),0);
 assert.equal(await lf.getByRole("button",{name:"Add Feedback"}).count(),0);
 await pictures(l,lf,"learner");
 await btn(f,"Edit report").click();await f.getByLabel("Listening",{exact:true}).selectOption("Strength demonstrated");
 await btn(f,"Preview report").click();await btn(f,"Publish update").click();await f.getByText("Report updated.").waitFor();
 await openPublication();await lf.getByText("Strength demonstrated",{exact:true}).waitFor();
}finally{await browser.close();await proxy.close();}
