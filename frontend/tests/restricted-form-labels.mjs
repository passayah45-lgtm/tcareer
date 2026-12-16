import assert from "node:assert/strict";
import {chromium} from "playwright";
import {localOrigin,previewOrigin} from "./local-origin.mjs";
const accounts=JSON.parse(process.env.FORM_TEST_ACCOUNTS),org=process.env.FORM_TEST_ORG;
const url=await localOrigin(previewOrigin("http://localhost:3467"),process.env.FORM_TEST_API);
const browser=await chromium.launch({channel:"chrome"});
try{
 const routes={
  company_admin:[["/organization/audit","Severity (Optional)"],["/organization/roles","Member role"]],
  recruiter:[["/recruiter/candidates","Portfolio availability (Optional)"],["/recruiter/pipeline","Sort applications by"]],
  platform_admin:[["/platform/audit","Target type (Optional)"],["/platform/verification","Verification status (Optional)"]]
 };
 for(const [role,cases] of Object.entries(routes)){
  const ctx=await browser.newContext(),p=await ctx.newPage();
  const [email,password]=accounts[role];
  await p.goto(url.origin+"/login?next="+encodeURIComponent(cases[0][0]));
  await p.locator("[name=email]").fill(email);await p.locator("[name=password]").fill(password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(u=>u.pathname!=="/login");
  for(const [path,label] of cases){
   await p.goto(url.origin+path+(role==="platform_admin"?"":"?org="+org));
   const input=p.getByLabel(label,{exact:true}).first();try {await input.waitFor({timeout:12000});} catch(e) {console.log(role,path,"headings:",await p.locator("main h1").allTextContents(),"captions:",await p.locator("main label>span").allTextContents());throw e;}
   for(const width of [1280,820,390]){
    await p.setViewportSize({width,height:850});
    const result=await input.evaluate(el=>({name:el.labels?.[0]?.innerText,shown:el.offsetWidth>0}));
    assert.ok(result.shown&&result.name.includes(label));
    await input.focus();assert.ok(await input.evaluate(el=>el===document.activeElement));
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),path+" overflows at "+width);
    console.log(role,path,width,"label and keyboard focus verified");
   }
  }
  if(role==="recruiter"){
   await p.goto(url.origin+"/ai/recruiter/jobs", {waitUntil:"networkidle"});
   const id=p.getByPlaceholder("Existing job ID"), draft=p.getByPlaceholder("Draft job description when no job ID is available");
   for(const [job,description,idRequired,draftRequired] of [["","",true,true],["","Unsubmitted draft",false,true],["demo","",true,false]]){
    await id.fill(job);await draft.fill(description);
    for(const [control,required] of [[id,Boolean(idRequired)],[draft,draftRequired]]){
     await p.waitForFunction(({hint,expected})=>{const e=[...document.querySelectorAll("input,textarea")].find(x=>x.placeholder===hint);return e?.labels?.length===1 && e.getAttribute("aria-required")===String(expected);},{hint:await control.getAttribute("placeholder"),expected:required});
     assert.equal(await control.getAttribute("aria-required"),String(required));
     assert.equal(await control.evaluate(e=>!!e.labels[0].querySelector(".field-mark-required")),required);
    }
   }
  }
  await ctx.close();
 }
}finally{await browser.close();await url.close()}
