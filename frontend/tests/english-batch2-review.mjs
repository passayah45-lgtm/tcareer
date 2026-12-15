// Isolated local acceptance. Do not enter a room or spend the owner's attendance correction.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const host=process.env.TCAREER_WORKSPACE_REVIEW==="1"?"http://localhost:3467":"http://localhost:3457", available="268a4443-2157-5651-bca5-43ad662756d4",used="6ea62293-4b6e-55ac-b6b7-827eabf67d04";
const offers={USD:"888ff289-c3e7-539f-80aa-c12e47b06b2a",GNF:"7ad20022-f56b-55f5-aa33-23e5f9381eaf"};
const browser=await chromium.launch({channel:"chrome"});
try{
 const guest=await browser.newPage();
 for(const source of ["USD","GNF"]){
   await guest.goto(host+"/language-learning/teachers/"+offers[source]);
   const target=source==="USD"?"GNF":"USD";
   await guest.getByLabel("Display currency").selectOption(target);
   await guest.getByText(source==="USD"?/Equivalent: 108000 GNF/:/Equivalent: 12.00 USD/).waitFor();
   await guest.getByText("Estimated conversion. The listed price is unchanged.").waitFor();
   assert.equal(await guest.getByText(/Local demonstration/).count(),0);
 }
 await guest.close();
 for(const [role,pair] of [["student","qa-canvasowner"],["instructor","qa-canvasowner"],["student","qa-suitebatch2finance"]]){
   const ctx=await browser.newContext(),p=await ctx.newPage(),errors=[];
   p.on("pageerror",e=>errors.push(e.name));
   const root=role==="student"?"/language-learning":"/instructor/language-teaching";
   const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json"),"utf8"));
   await p.goto(host+"/login?next="+encodeURIComponent(root+"/dashboard"));
   await p.locator("[name=email]").fill(creds.email);await p.locator("[name=password]").fill(creds.password);
   await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(host+root+"/dashboard");
   for(const width of [1280,820,390]){
     await p.setViewportSize({width,height:880});await p.goto(host+root+"/dashboard");
     await p.getByRole("heading",{name:"Learning records",exact:true}).waitFor();
     const summaries=p.getByRole("navigation",{name:"Homework and feedback"});
     await summaries.getByRole("link",{name:role==="instructor"?/^Homework review/:/^My Homework/}).waitFor();
     const metric=summaries.getByRole("link",{name:/^Lesson Feedback/});
     assert.ok(await metric.evaluate(el=>parseFloat(getComputedStyle(el).borderTopWidth)>=1),"Metric card border must render with valid theme colors");
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
     if(pair==="qa-canvasowner"&&process.env.TCAREER_BATCH2_EVIDENCE&&width!==820){
       await p.screenshot({path:join(process.env.TCAREER_BATCH2_EVIDENCE,"batch2-"+role+"-"+width+".png")});
     }
     if(pair==="qa-suitebatch2finance"){
       await p.getByText("Local payment simulation",{exact:true}).click();
       await p.getByLabel("Demo offer").selectOption(offers.USD);await p.getByLabel("Simulation currency").selectOption("GNF");
       await p.getByRole("button",{name:"Create demo quote"}).click();
       const quote=p.locator("#commercial-demo article").first();
       await quote.getByText(/108000 GNF · quoted/).waitFor();
       const outcome=width===820?"failure":"success";
       await quote.getByRole("button",{name:"Simulate "+outcome}).click();
       await quote.getByText(new RegExp("108000 GNF · "+outcome)).waitFor();
       assert.equal(errors.length,0,errors.join(","));
       console.log(width,"disposable learner quote and simulated",outcome,"passed");
       continue;
     }
     await p.goto(host+root+"/lessons/"+available+"/materials");
     await p.getByRole("heading",{name:"Automatic lesson report"}).waitFor();
     await p.getByText("Teacher feedback",{exact:true}).click();
     await p.getByText("No teacher feedback has been published for this lesson yet.",{exact:true}).waitFor();
     assert.equal(await p.getByRole("button",{name:"Add personalized feedback"}).count(),role==="instructor"?1:0);
     if(role==="instructor"){
       for(const [id,locked] of [[available,false],[used,true]]){
         await p.goto(host+root+"/lessons/"+id);
         await p.getByText("Attendance and participation",{exact:true}).click();
         if(locked)await p.getByText(/^Teacher correction used/).waitFor();
         else await p.getByRole("button",{name:"Review attendance"}).waitFor();
       }
     }
     assert.equal(errors.length,0,errors.join(","));
     console.log(role,width,"dashboard, currency, read-only attendance, factual report and role-specific actions passed");
   }
   await ctx.close();
 }
}finally{await browser.close();}

