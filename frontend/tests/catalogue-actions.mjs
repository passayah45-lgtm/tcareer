import assert from "node:assert/strict";
import {chromium} from "playwright";
import {localOrigin} from "./local-origin.mjs";

const accounts=JSON.parse(process.env.CATALOGUE_ACCOUNTS);
const proxy=await localOrigin("http://127.0.0.1:3531",process.env.TCAREER_TEST_API);
const browser=await chromium.launch({channel:"chrome"});
try{
 for(const [role,width] of [["internal",390],["student",1280],["guest",820]]){
  const ctx=await browser.newContext({viewport:{width,height:850}});
  try{
   await ctx.route(url=>url.origin!==proxy.origin,r=>r.abort());
   const p=await ctx.newPage();
   const privateRequests=[];
   p.on("request",r=>{if(/\/api\/v1\/(careers\/|jobs\/student\/)/.test(r.url()))privateRequests.push(new URL(r.url()).pathname);});
   if(role!=="guest"){
     const [email,password]=accounts[role];
     assert.equal(email,role+"@catalogue.example.test");
     await p.goto(proxy.origin+"/login");
     await p.locator("#login-email").fill(email);
     await p.locator("#login-password").fill(password);
     await p.getByRole("button",{name:"Sign in",exact:true}).click();
     await p.waitForURL(proxy.origin+(role==="internal"?"/reviewer/dashboard":"/dashboard"));
   }
   await p.goto(proxy.origin+"/jobs");
   await p.getByRole("heading",{name:"Demo analyst vacancy"}).waitFor();
   if(role!=="guest")await p.getByTitle("Account and workspaces").waitFor();
   assert.equal(await p.getByRole("link",{name:"Saved jobs",exact:true}).count(),role==="student"?1:0);
   if(role==="student"){
     const response=p.waitForResponse(r=>r.request().method()==="POST" && r.url().endsWith("/jobs/student/saved/"));
     await p.getByRole("button",{name:"Save",exact:true}).click();
     assert.equal((await response).status(),201);
   }
   await p.getByRole("link",{name:"View",exact:true}).click();
   await p.getByRole("heading",{name:"Demo analyst vacancy"}).waitFor();
   if(role==="student")await p.getByRole("button",{name:"Apply",exact:true}).waitFor();
   else if(role==="guest")await p.getByRole("link",{name:"Sign in to apply"}).waitFor();
   else{
     assert.equal(await p.getByRole("heading",{name:"Apply",exact:true}).count(),0);
     assert.equal(await p.getByRole("button",{name:"Save job"}).count(),0);
     assert.deepEqual(privateRequests,[]);
   }
   await p.goto(proxy.origin+"/tracks/"+process.env.DEMO_TRACK);
   await p.getByRole("heading",{name:"Demo business track",exact:true}).first().waitFor();
   if(role!=="guest")await p.getByTitle("Account and workspaces").waitFor();
   const start=p.getByRole("button",{name:"Start this track"});
   if(role==="student"){await start.click();await p.getByText("Enrolled in this track",{exact:true}).waitFor();}
   else if(role==="guest")await start.waitFor();
   else assert.equal(await start.count(),0);
   if(role==="internal"){
     await p.goto(proxy.origin+"/courses/demo-public-writing");
     await p.getByRole("button",{name:/Demo public sample/}).click();
     await p.getByText("One public paragraph.",{exact:true}).waitFor();
     assert.equal(await p.getByText("Nonpublic paragraph.").count(),0);
     assert.equal(await p.getByRole("link",{name:/Enrolled lesson/}).count(),0);
     assert.equal(await p.getByRole("button",{name:/Enroll|Mark lesson complete/}).count(),0);
   }
   console.log(role+": catalogue and role-specific actions verified");
  }finally{await ctx.close();}
 }
}finally{await browser.close();await proxy.close();}
