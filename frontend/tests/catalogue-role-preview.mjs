// Read-only checks on the two existing personal QA sign-ins; never print secrets.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const origin="http://127.0.0.1:3526";
const before=process.argv[2]==="before";
const browser=await chromium.launch({channel:"chrome"});
try{
 for(const [alias,width] of [["reviewer-phase2",1280],["lead-phase2",390]]){
  const ctx=await browser.newContext({viewport:{width,height:850}});
  try {
   await ctx.route(url=>url.origin!==origin,r=>r.abort());
   const [email,password]=(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","independent-review-qa",alias+".txt"),"utf8")).trim().split(/\r?\n/);
   assert.equal(email,alias+"@classroom.example.test");
   const page=await ctx.newPage();
   await page.goto(origin+"/login");
   await page.locator("#login-email").fill(email);
   await page.locator("#login-password").fill(password);
   const login=page.waitForResponse(r=>r.url()===origin+"/api/v1/auth/login/");
   await page.getByRole("button",{name:"Sign in",exact:true}).click();
   const signed=(await (await login).json()).data;
   assert.equal(signed.user.role,"internal");
   await page.waitForURL(origin+"/reviewer/dashboard");
   await page.getByText("Total assignments",{exact:true}).waitFor();
   const api=async path=>ctx.request.get(origin+"/api/v1/"+path,{headers:{Authorization:"Bearer "+signed.access}});
   assert.deepEqual((await (await api("staff/workspaces/")).json()).data.workspaces,{"LMS Review":"/reviewer/dashboard"});
   for(const path of ["jobs/","courses/","tracks/"])assert.equal((await api(path)).status(),200,path);
   for(const path of ["jobs/student/saved/","jobs/student/applications/","careers/portfolio/me/","careers/resumes/"])assert.equal((await api(path)).status(),403,path);
   await page.goto(origin+"/jobs");
   await page.getByTitle("Account and workspaces").waitFor();
   assert.equal(await page.getByRole("link",{name:"Saved jobs",exact:true}).count(),before?1:0);
   await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,`${before?"before":"after"}-${alias}-jobs.png`)});
   if(!before){
     for(const path of ["/saved-jobs","/applications","/career-profile","/resumes","/portfolio/edit"]){
       await page.goto(origin+path);
       await page.getByRole("alert").filter({hasText:"Access restricted"}).waitFor();
     }
     for(const [path,title] of [["/courses","Courses"],["/tracks","Career Tracks"]]){
       await page.goto(origin+path);
       await page.getByRole("heading",{name:title,exact:true}).first().waitFor();
       assert.equal(await page.getByRole("button",{name:"Try again"}).count(),0);
     }
     const courses=(await (await api("courses/")).json()).data;
     assert.ok(courses.length);
     await page.goto(origin+"/courses/"+courses[0].slug);
     await page.getByRole("heading",{name:courses[0].title,exact:true}).waitFor();
     await page.getByTitle("Account and workspaces").waitFor();
     assert.equal(await page.getByText(/checking enrollment|could not check your enrollment/i).count(),0);
   }
   console.log(alias+": "+(before?"confirmed original Saved jobs link":"corrected catalogue and private destinations verified")+"; public 200, private 403.");
  }finally{await ctx.close();}
 }
}finally{await browser.close();}
