import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3507"),evidence=process.env.TCAREER_EVIDENCE_DIR;
const roles=[
 ["learner","student-qa-suitecoursereadertwo.json",["/language-learning","/language-learning/practice","/language-learning/teachers","/resumes/new","/resume/edit","/portfolio/edit","/ai/learning/plans","/ai/learning/history","/settings/notifications","/settings/privacy"]],
 ["instructor","instructor-qa-suitecoursereadertwo.json",["/instructor/courses/new","/instructor/language-teaching","/instructor/language-teaching/availability","/instructor/language-teaching/preparation","/instructor/language-teaching/lessons"]],
];
const rows=[],errors=[],browser=await chromium.launch({channel:"chrome"});
try{
 for(const [role,file,routes] of roles){
  const context=await browser.newContext({reducedMotion:"reduce"}),page=await context.newPage();
  const qa=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",file),"utf8"));
  assert.ok(qa.email.endsWith("@classroom.example.test"));
  await page.goto(origin+"/login?next="+encodeURIComponent(routes[0]));
  await page.getByLabel("Email address",{exact:true}).fill(qa.email);await page.locator("[name=password]").fill(qa.password);
  await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(origin+routes[0]);
  for(const route of routes){
   await page.goto(origin+route);await page.waitForLoadState("networkidle");
   const row={role,route,path:new URL(page.url()).pathname,layouts:0};
   const inspect=await page.evaluate(()=>{
    const visible=e=>e.getClientRects().length>0&&!e.closest("[hidden]");
    const fields=[...document.querySelectorAll("input:not([type=hidden]),textarea,select")].filter(visible);
    const missing=fields.filter(f=>!f.disabled&&(f.required||f.getAttribute("aria-required")==="true")&&!([...f.labels||[]].some(l=>l.querySelector(".field-mark-required"))||f.closest("fieldset")?.querySelector("legend .field-mark-required")));
    return {visible:fields.length,required:fields.filter(f=>!f.disabled&&(f.required||f.getAttribute("aria-required")==="true")).length,missing:missing.map(f=>f.id||f.name||f.tagName)};
   });
   Object.assign(row,inspect);
   for(const width of [1280,820,390])for(const theme of ["light","dark"]){
    await page.setViewportSize({width,height:860});await page.emulateMedia({colorScheme:theme});
    await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    if(!await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))errors.push(route+" overflow "+width);
    if(width===390&&theme==="dark"||width===1280&&theme==="light")await page.screenshot({path:join(evidence,role+route.replaceAll("/","-")+"-"+width+"-"+theme+".png"),animations:"disabled"});
    row.layouts++;
   }
   if(row.path!==route||row.missing.length)errors.push(route+" redirect or missing indicators");
   rows.push(row);console.log(JSON.stringify(row));
  }
  await context.close();
 }
}finally{await browser.close();await writeFile(join(evidence,"role-form-coverage.json"),JSON.stringify({rows,errors},null,2));console.log(evidence);}
assert.deepEqual(errors,[]);
