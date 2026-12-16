import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const before=process.env.TCAREER_CHECKOUT_BEFORE==="1";
const origin=before?"http://127.0.0.1:3574":"http://127.0.0.1:3576",home=before?"D:/T-Career-Development/l10-package-review-1213":"D:/T-Career-Development/l10-checkout-ux";
const evidence=process.env.TCAREER_EVIDENCE_DIR,edited=process.env.TCAREER_CHECKOUT_EDITED==="1";
assert.ok(evidence.replaceAll("\\","/").startsWith("D:/T-Career-Development/evidence/"));
async function captures(page,name){
 for(const width of [1280,820,390])for(const theme of ["light","dark"]){
  await page.setViewportSize({width,height:900});await page.emulateMedia({colorScheme:theme});
  await page.evaluate(t=>{document.documentElement.classList.toggle("dark",t==="dark");window.scrollTo(0,0)},theme);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+" overflow");
  await page.screenshot({path:join(evidence,name+"-"+width+"-"+theme+".png"),fullPage:true,animations:"disabled"});
 }
}
for(const channel of ["chrome","msedge"]){
 const browser=await chromium.launch({channel});
 try{for(const role of ["student","instructor"]){
  const ctx=await browser.newContext(),page=await ctx.newPage();
  try{
   const errors=[],starts=[];
   page.on("pageerror",e=>errors.push(e.name));
   page.on("response",r=>{const path=new URL(r.url()).pathname;if(path.startsWith("/api/v1/local-packages/")&&r.status()>=400)errors.push(path+" "+r.status())});
   page.on("request",r=>{if(r.method()==="POST"&&r.url().endsWith("/subscriptions/"))starts.push(r.method())});
   await page.route(u=>u.origin!==origin,r=>r.abort());
   const [email,pw]=(await readFile(join(home,"private",role+".txt"),"utf8")).trim().split(/\r?\n/);
   await page.goto(origin+"/login?next="+encodeURIComponent(role==="student"?"/language-learning/subscriptions":"/instructor/language-teaching/packages"));
   await page.getByLabel(/^Email/).fill(email);await page.getByLabel(/^Password/).first().fill(pw);
   await page.getByRole("button",{name:"Sign in",exact:true}).click();
   const btn=name=>page.getByRole("button",{name,exact:true});
   if(before){await (role==="instructor"?page.getByLabel(/Price per lesson/):page.getByText("Awaiting confirmation",{exact:true}).first()).waitFor();await captures(page,channel+"-before-"+role);assert.equal(starts.length,0);continue}
   if(role==="instructor"){
     await page.getByText("Published terms · Revision 2").waitFor();
     if(edited){await page.getByText("Pending edits · Revision 3").waitFor();assert.equal(await page.getByLabel(/Price per lesson/).inputValue(),"5.00")}
     await captures(page,channel+"-teacher");
   }else{
     const list=()=>btn("Back to subscriptions").click();
     await page.getByRole("heading",{name:"Morgan",exact:true}).waitFor();
     await captures(page,channel+"-active");
     await page.getByRole("button",{name:/Scheduled lessons/}).first().click();
     await page.getByText("No scheduled records in this view.").waitFor();
     await btn("Active").click();await btn("Schedule lessons").click();
     await page.getByRole("heading",{name:"Schedule next lesson"}).waitFor();await list();
     await btn("Manage renewal").click();
     if(!edited){
       await page.getByRole("button",{name:/8 lessons per month/}).click();await btn("Review next-cycle change").click();
       await btn("Confirm next-cycle terms").click();await btn("Plan and renewal").click();
       await page.getByText(/8 lessons · Accepted revision/).waitFor();
       await btn("Stop future renewal").click();await btn("Confirm stop renewal").click();
     }else{await page.getByText(/no longer available for renewal/i).waitFor()}
     await list();await btn("Monthly plans").click();
     const plan=page.locator("section").filter({has:page.getByRole("heading",{name:"Riley · English"})}).last();
     await plan.getByRole("button",{name:/16 lessons per month/}).click();await btn("Review checkout").click();
     assert.equal(starts.length,0);await page.getByText("$208.00",{exact:true}).waitFor();
     if(edited){assert.equal(await page.getByText("$5.00",{exact:true}).count(),0)}
     await captures(page,channel+"-review");
     await btn("Confirm checkout request").focus();await page.keyboard.press("Enter");
     await page.getByText(/Awaiting authorized confirmation/).waitFor();
     assert.equal(starts.length,1);assert.equal(await btn("Plan and renewal").count(),0);
     await page.reload();await btn("Pending").click();
     const requests=page.getByRole("article").filter({has:page.getByRole("heading",{name:"Riley",exact:true})});
     await requests.first().waitFor();assert.equal(await requests.count(),1);
     await captures(page,channel+"-pending");await requests.getByRole("button",{name:"Review request"}).click();
     await btn("Abandon checkout").click();await btn("Confirm abandonment").click();await page.getByText("Abandoned",{exact:true}).waitFor();
     await btn("History and references").click();await btn("Copy reference").waitFor();
     assert.equal(await btn("Schedule lessons").count(),0);
   }
   assert.deepEqual(errors,[]);console.log(channel,role,edited?"pending revision verified":"lifecycle verified");
  }finally{await ctx.close()}
 }}finally{await browser.close()}
}
