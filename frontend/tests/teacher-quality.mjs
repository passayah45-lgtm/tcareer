import {chromium} from "playwright";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {localOrigin} from "./local-origin.mjs";

const evidence=process.env.TCAREER_EVIDENCE_DIR;
assert(evidence?.replaceAll("\\","/").startsWith("D:/T-Career-Development/evidence/"));
const fixture=process.env.TCAREER_QUALITY_OFFER;
const proxy=fixture?await localOrigin(process.env.TCAREER_QUALITY_UI || "http://127.0.0.1:3559",process.env.TCAREER_QUALITY_API):null;
const origin=proxy?.origin??"http://127.0.0.1:3558";
async function layouts(page,channel,view){
 for(const width of [1280,820,390])for(const theme of ["light","dark"]){
  await page.setViewportSize({width,height:900});
  await page.emulateMedia({colorScheme:theme});
  await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),view+" overflow at "+width);
  await page.screenshot({path:join(evidence,[channel,view,width,theme].join("-")+".png"),fullPage:true});
 }
}
try{for(const channel of ["chrome","msedge"]){
 const browser=await chromium.launch({channel});
 try{
  const page=await browser.newPage();
  await page.route(u=>u.origin!==origin,r=>r.abort());
  const errors=[];
  page.on("pageerror",e=>errors.push(e.name));
  if(fixture){
   await page.goto(origin+"/language-learning/teachers/"+fixture+"#teacher-reviews");
   const area=page.locator("#teacher-reviews");
   await area.getByText("2 / 5 · 1 published review",{exact:true}).waitFor();
   await area.getByText("Synthetic lesson review for testing.",{exact:true}).waitFor();
   await layouts(page,channel,"positive-quality");
   await area.getByRole("button",{name:/^5 stars/}).click();
   await area.getByText("No published reviews with this rating.").waitFor();
   await area.getByRole("button",{name:/^2 stars/}).click();
   await area.getByText("Synthetic lesson review for testing.",{exact:true}).waitFor();
  }else{
   const root="/language-learning/languages/fr/teachers";
   await page.goto(origin+root);
   await page.getByRole("link",{name:"Local QA French Teacher",exact:true}).click();
   await page.getByText("Approved to teach French",{exact:true}).waitFor();
   await page.getByRole("heading",{name:"Teacher-reported qualifications"}).waitFor();
   await page.locator("#teacher-reviews").getByText("No published reviews yet.").waitFor();
   await layouts(page,channel,"french-profile");
   const [email,pw]=(await readFile("D:/T-Career-Development/l19-qa-1212/private/teacher.txt","utf8")).trim().split(/\r?\n/);
   await page.goto(origin+"/login");
   await page.locator("#login-email").fill(email);
   await page.locator("#login-password").fill(pw);
   await page.getByRole("button",{name:"Sign in",exact:true}).click();
   await page.waitForURL(u=>!u.pathname.startsWith("/login"));
   await page.goto(origin+"/instructor/language-teaching/reviews");
   await page.getByRole("heading",{name:"Teaching activity and feedback"}).waitFor();
   await page.getByText("0 verified completed French lessons",{exact:true}).waitFor();
   await layouts(page,channel,"teacher-quality-desk");
   await page.getByRole("link",{name:/^4 stars/}).click();
   await page.locator("#teacher-reviews").getByText("No published reviews with this rating.").waitFor();
   await page.getByRole("button",{name:"Show all reviews"}).click();
   await page.locator("#teacher-reviews").getByText("No published reviews yet.").waitFor();
  }
  assert.deepEqual(errors,[]);
  console.log(channel,fixture?"positive quality and filters passed":"French profile, private teacher desk and empty filters passed");
 }finally{await browser.close()}
}}finally{await proxy?.close()}
