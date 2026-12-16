import {chromium} from "playwright";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";

const out=process.env.TCAREER_EVIDENCE_DIR;
assert(out?.replaceAll("\\","/").startsWith("D:/T-Career-Development/evidence/"));
const final=process.env.TCAREER_L17_FINAL_QA==="1";
const quality=process.env.TCAREER_L19_QA==="1";
const origin=quality?"http://127.0.0.1:3558":final?"http://127.0.0.1:3556":"http://127.0.0.1:3550", desk="/language-learning/academic/certification";
console.log(out);
for(const channel of ["chrome","msedge"]){
 const browser=await chromium.launch({channel});
 const title=channel==="chrome"?"French · Everyday greetings":"Français · Les salutations";
 const errors=[];
 const btn=(p,name)=>p.getByRole("button",{name,exact:true});
 const card=p=>p.locator("article").filter({hasText:title});
 async function sign(role){
  const p=await browser.newPage();
  await p.route(u=>u.origin!==origin,r=>{console.log("Blocked outside preview",new URL(r.request().url()).origin);return r.abort()});
  p.setDefaultTimeout(15000);
  p.on("pageerror",e=>errors.push(e.name));
  p.on("response",r=>{if(r.status()>=400&&r.url().includes("/certificates/"))console.log(channel,role,r.status(),new URL(r.url()).pathname)});
  const [email,password]=(await readFile("D:/T-Career-Development/"+(quality?"l19-qa-1212":final?"l17-final-1212":"l17-qa-1211")+"/private/"+role+".txt","utf8")).trim().split(/\r?\n/);
  assert.equal(email,role+"@l17.example.test");
  await p.goto(origin+"/login");
  await p.locator("#login-email").fill(email);
  await p.locator("#login-password").fill(password);
  await btn(p,"Sign in").click();
  if(["browser","learner"].includes(role)){
    await p.waitForURL(origin+"/dashboard");
    await p.goto(origin+"/certificates");
    await p.getByText("Assessment history",{exact:true}).waitFor();
  }else{
    await p.waitForURL(origin+"/language-learning/academic");
    await p.getByRole("link",{name:"Certification",exact:true}).click();
    await p.waitForURL(origin+desk);
    await p.getByText("Programme revisions",{exact:true}).waitFor();
    assert.equal(await p.locator('a[href="/certificates"],a[href="/jobs"]').count(),0);
  }
  return p;
 }
 async function layouts(p,name){
  for(const width of [1280,820,390])for(const theme of ["light","dark"]){
   await p.setViewportSize({width,height:900});
   await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   await p.evaluate(async()=>{
    await document.fonts.ready;
    window.scrollTo({top:0,behavior:"instant"});
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   });
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+" overflow "+width);
   await p.screenshot({path:join(out,[channel,name,width,theme].join("-")+".png"),fullPage:true});
  }
 }
 try {
  console.log(channel,"prepare");
  const a=await sign("author");
  if(final){
    await a.getByRole("heading",{name:"Your certification responsibilities"}).waitFor();
    assert.match(await a.getByRole("region",{name:"Certification responsibilities"}).innerText(),/French[\s\S]*Prepare programmes/);
    assert(!(await a.getByRole("region",{name:"Certification responsibilities"}).innerText()).includes("English"));
    await a.getByRole("button",{name:/^Changes requested/}).click();
    assert.equal(await a.getByText("0 records",{exact:true}).count(),1);
    await btn(a,"Clear filters").click();
    await a.getByLabel("Search by programme title").fill("QA unmatched record");
    assert.equal(await a.getByText("0 records",{exact:true}).count(),1);
    await btn(a,"Clear filters").click();
  }
  const exists=await card(a).count();
  if(!exists||process.env.TCAREER_REVIEW_EDITOR==="1"){
   await btn(a,"New programme").click();
   await btn(a,"Save revision").click();
   assert(await a.locator('[name="title"]').evaluate(e=>document.activeElement===e));
   await a.waitForFunction(()=>{
    const e=document.activeElement;
    const r=e.getBoundingClientRect();
    return e.getAttribute("name")==="title"&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e;
   },undefined,{timeout:2000}).catch(async()=>{
    await a.screenshot({path:join(out,channel+"-validation.png")});
   });
   assert(await a.locator('[name="title"]').evaluate(e=>{
     const r=e.getBoundingClientRect();
     return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e;
   }),"Title must be unobstructed after validation");
   for(const [key,value] of Object.entries({title,description:"Recognize an everyday greeting in context.",threshold:"80",attempts:"2",prompt0:"Quel mot s’utilise pour saluer le matin ?",weight0:"100",minimum0:"80",first0:"Bonjour",second0:"Au revoir"})){
    await a.locator('form [name="'+key+'"]').fill(value);
   }
   for(const key of ["level","reviewer","key0"])await a.locator('[name="'+key+'"]').selectOption({index:1});
   if(final){
     await btn(a,"Add choice").click();
     await a.getByRole("textbox",{name:/^Choice 3/}).fill("Bonsoir");
   }
   await layouts(a,"editor");
   await btn(a,exists?"Cancel editing":"Save revision").click();
   await card(a).waitFor();
  }
  if(await btn(card(a),"Submit for review").count()){
   await btn(card(a),"Submit for review").click();
   await card(a).getByText("Submitted",{exact:true}).waitFor();
  }
  console.log(channel,"independent review");
  const r=await sign("reviewer");
  if(await btn(card(r),"Approve revision").count()){
   await layouts(r,"review");
   await btn(card(r),"Approve revision").click();
   await card(r).getByText("Approved",{exact:true}).waitFor();
  }
  const p=await sign("publisher");
  if(await btn(card(p),"Publish programme").count()){
   await btn(card(p),"Publish programme").click();
   await card(p).getByText("Published",{exact:true}).waitFor();
  }
  await layouts(p,"published");
  if(final){
    await a.reload();
    await a.getByLabel("Search by programme title").fill(title);
    const revisionTitle=channel==="chrome"?"Revision evidence · matin":"Révision · salutation";
    const previous=card(a);
    if(await btn(previous,"Prepare revision").count()){
      await btn(previous,"Prepare revision").click();
      assert.equal(await a.getByRole("textbox",{name:/^Choice 3/}).inputValue(),"Bonsoir");
      assert.equal(await a.locator('[name="key0"]').inputValue(),"0");
      await a.locator('form [name="title"]').fill(revisionTitle);
      await btn(a,"Save revision").click();
      await previous.getByText("Published",{exact:true}).waitFor();
      assert.equal(await a.getByLabel("Search by programme title").inputValue(),title);
    }
    await a.getByLabel("Search by programme title").fill(revisionTitle);
    const next=a.locator("article").filter({hasText:revisionTitle});
    await next.getByText("Draft",{exact:true}).waitFor();
    assert.match(await next.innerText(),/Edition 2/);
    assert.match(await next.innerText(),/3\. Bonsoir/);
    assert.match(await next.innerText(),/1\. Bonjour \(Correct\)/);
  }
  const learner=await sign(channel==="chrome"?"browser":"learner");
  console.log(channel,"learner");
  await layouts(learner,"catalogue");
  if(await btn(card(learner),"Register and start").count()){
    await btn(card(learner),"Register and start").click();
    await btn(learner,"Submit assessment").waitFor();
  }
  if(await btn(learner,"Submit assessment").count()){
   await layouts(learner,"assessment");
   await learner.getByLabel("Bonjour",{exact:true}).check();
   await btn(learner,"Submit assessment").click();
   await learner.getByText(/Awaiting issuance/).waitFor();
  }
  await p.reload();
  await p.getByText("Programme revisions",{exact:true}).waitFor();
  if(await btn(card(p),"Issue demonstration certificate").count()){
   await btn(card(p),"Issue demonstration certificate").click();
   await btn(card(p),"Revoke certificate").waitFor();
  }
  await learner.reload();
  await btn(learner,"Download PDF").waitFor();
  await layouts(learner,"issued");
  const download=learner.waitForEvent("download");
  await btn(learner,"Download PDF").click();
  const file=join(out,channel+".pdf");
  await (await download).saveAs(file);
  assert((await readFile(file)).toString("ascii",0,5)==="%PDF-");
  const href=await learner.getByRole("link",{name:"Verify credential"}).getAttribute("href");
  assert.match(href,/^\/verify\/LQA-[0-9A-F]{32}$/);
  const guest=await browser.newPage();
  await guest.goto(origin+href);
  await guest.getByText("Valid demonstration record",{exact:true}).waitFor();
  assert(!(await guest.locator("body").innerText()).includes("@l17"));
  if(final){
    await guest.getByText("Name withheld",{exact:true}).waitFor();
    await guest.getByText("QA practice scale",{exact:true}).waitFor();
    await guest.context().grantPermissions(["clipboard-read","clipboard-write"],{origin});
    await guest.getByRole("button",{name:"Copy identifier"}).click();
    assert.equal(await guest.evaluate(()=>navigator.clipboard.readText()),href.split("/").pop());
    const unknown=await browser.newPage();
    await unknown.goto(origin+"/verify/LQA-UNKNOWN-NOT-ISSUED");
    await unknown.getByText("No certificate was found with that number.").waitFor();
    assert.equal(await unknown.getByText("Valid demonstration record").count(),0);
    await unknown.close();
  }
  await layouts(guest,"verify");
  await learner.goto(origin+desk);
  await learner.getByRole("alert").waitFor();
  assert.equal(await btn(learner,"New programme").count(),0);
  assert.deepEqual(errors,[]);
  console.log(channel,"passed");
 }finally{await browser.close()}
}
