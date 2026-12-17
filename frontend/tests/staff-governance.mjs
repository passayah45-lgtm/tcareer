// Sign in through the normal local UI; never print credentials or capture the login page.
import assert from "node:assert/strict";
import {mkdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3483");
const privateDir=join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private");
const folder=join(process.env.TEMP,"governance-role-screens");
await mkdir(folder,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),staff="/platform/staff",desk="/language-learning/academic";
const button=(p,name)=>p.getByRole("button",{name,exact:true});
async function signIn(label,route,file){
 const credential=JSON.parse((await readFile(join(privateDir,file??"governance/"+label+".json"),"utf8")).replace(/^\uFEFF/,""));
 assert.ok(credential.email.endsWith("@classroom.example.test"));
 const p=await browser.newPage({viewport:{width:1280,height:900}});
 await p.goto(origin+"/login?next="+encodeURIComponent(route));
 await p.getByLabel("Email address",{exact:true}).fill(credential.email);
 await p.locator("[name=password]").fill(credential.password);
 await button(p,"Sign in").click();
 await p.waitForURL(origin+route);
 return p;
}
async function capture(p,label){
 if(process.env.GOVERNANCE_JOURNEY_ONLY==="1")return;
 for(const width of [1280,820,390]){
  await p.setViewportSize({width,height:900});
  for(const theme of ["light","dark"]){
   await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),label+" overflow "+width);
   await p.screenshot({path:join(folder,label+"-"+width+"-"+theme+".png"),fullPage:true});
  }
 }
 await p.setViewportSize({width:1280,height:900});
 console.log(label+": checked six viewport/theme combinations");
}
try{
 const root=await signIn("qa-super-admin",staff);
 await button(root,"Identity checks").click();
 await root.getByText("Record a staff identity decision").waitFor();
 await capture(root,"root");
 const dir=await signIn("director",staff);
 await button(dir,"Academic oversight").click();
 await dir.getByText("Published curriculum coverage").waitFor();
 assert.equal(await button(dir,"Identity checks").count(),0);
 await capture(dir,"director");
 const mgr=await signIn("delegated-admin",staff);
 await button(mgr,"Staff directory").click();
 await mgr.getByText("QA Teacher Author",{exact:true}).waitFor();
 assert.equal(await button(mgr,"Identity checks").count(),0);
 await capture(mgr,"delegated-admin");
 for(const [label,file] of [["author"],["reviewer"],["publisher"],["teacher-author"],["legacy-author","academic-author-qa.json"]]){
  const page=await signIn(label,desk,file);
  await page.getByRole("heading",{name:/Academic publishing/i}).first().waitFor();
  await page.getByLabel("Author name (Optional)",{exact:true}).waitFor();
  assert.equal(await page.getByText("Organization admin access required").count(),0);
  await capture(page,label);await page.close();
 }
 for(const label of ["teacher","learner","recruiter","organization","candidate"]){
  const p=await signIn(label,staff);
  await p.getByText(/Access restricted/).first().waitFor();
  assert.equal(await button(p,"Identity checks").count(),0);
  await capture(p,label);await p.close();
 }
 await button(dir,"Appointments").first().click();
 await dir.getByLabel("Account email or name").fill("governance-teacher-candidate-qa@classroom.example.test");
 await button(dir,"Find account").click();
 await dir.getByRole("button",{name:/QA Teacher Candidate.*governance-teacher-candidate/}).click();
 await dir.getByText("Identity attested",{exact:false}).waitFor();
 await dir.getByRole("combobox",{name:/^Role\b/}).selectOption("academic_author");
 await button(dir,"Review appointment").click();await button(dir,"Confirm invitation").click();
 await dir.getByText(/Invitation sent/).waitFor();
 const candidate=await signIn("teacher-candidate","/staff/invitations");
 await button(candidate,"Review invitation").click();await button(candidate,"Accept appointment").click();
 await candidate.getByText(/Appointment accepted/).waitFor();
 await candidate.goto(origin+desk);await button(candidate,"New material").waitFor();
 await button(dir,"Access review").click();
 await candidate.getByTitle("Account and workspaces",{exact:true}).click();
 await candidate.getByRole("navigation",{name:"Switch workspace"}).getByRole("link",{name:"Teaching",exact:true}).waitFor();
 await candidate.getByRole("navigation",{name:"Switch workspace"}).getByRole("link",{name:"Academic publishing"}).waitFor();
 await dir.getByLabel("Staff name").fill("QA Teacher Candidate");await button(dir,"Search").click();
 const row=dir.locator("article").filter({hasText:/QA Teacher Candidate/}).filter({hasText:/Active/i});
 await row.getByRole("button",{name:"Change access"}).click();
 await dir.getByRole("combobox",{name:/^Action\b/}).selectOption("revoked");
 await dir.getByLabel("Reason",{exact:true}).fill("End of disposable browser verification.");
 await button(dir,"Confirm change").click();await dir.getByText("Access updated.").waitFor();
 await candidate.reload();await candidate.getByText(/Access restricted/).first().waitFor();
 await candidate.getByTitle("Account and workspaces",{exact:true}).click();
 const switcher=candidate.getByRole("navigation",{name:"Switch workspace"});
 assert.equal(await switcher.getByRole("link",{name:"Academic publishing"}).count(),0);
 await switcher.getByRole("link",{name:"Teaching",exact:true}).click();await candidate.waitForURL(origin+"/instructor/dashboard");
 console.log("Invitation, recipient acceptance and live-session revocation passed.");
} finally {await browser.close()}
