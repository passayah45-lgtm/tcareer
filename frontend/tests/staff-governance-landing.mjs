import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3483"),privateDir=join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private");
const browser=await chromium.launch({channel:"chrome"});
try{
 for(const [file,path] of [
  ["academic-author-qa","/language-learning/academic"],["governance/teacher","/instructor/dashboard"],
  ["governance/learner","/dashboard"],["governance/recruiter","/recruiter/dashboard"],
  ["governance/organization","/organization/dashboard"],["governance/qa-super-admin","/platform/dashboard"]]){
  const u=JSON.parse((await readFile(join(privateDir,file+".json"),"utf8")).replace(/^\uFEFF/,""));
  assert.ok(u.email.endsWith("@classroom.example.test"));
  const p=await browser.newPage({viewport:{width:390,height:844}});
  await p.goto(origin+"/login");await p.getByLabel("Email address",{exact:true}).fill(u.email);
  await p.locator("[name=password]").fill(u.password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+path);
  if(file==="governance/qa-super-admin"){
   await p.goto(origin+"/platform/staff");await p.getByRole("combobox",{name:/Management section/}).selectOption("directory");
   await p.getByLabel("Staff name").fill("No matching QA staff member 1740");
   await p.getByRole("button",{name:"Search",exact:true}).click();
   await p.getByText("No matching records.",{exact:true}).waitFor();
  }
  console.log("No-next sign-in:",file,path);await p.close();
 }
} finally {await browser.close()}
