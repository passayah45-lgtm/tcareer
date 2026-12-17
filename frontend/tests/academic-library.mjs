// Explicit local acceptance journey; no production credentials, accounts or network destinations.
import assert from "node:assert/strict";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3479"),library="/language-learning/curriculum",desk="/language-learning/academic";
const appointed=process.env.TCAREER_GOVERNANCE_ACCEPTANCE==="1";
const folder=join(process.env.TEMP,appointed?"governance-publication-screens":"batch3-academic-screens"),privateDir=join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private");
await mkdir(folder,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),nonce=Date.now().toString(36),title="Demo editorial review "+nonce;
const btn=(p,name)=>p.getByRole("button",{name,exact:true});
async function login(role,route){
 const learnerPair=process.env.ACADEMIC_QA_LEARNER||"qa-suiteacademic";
 assert.match(learnerPair,/^qa-suite[a-z0-9]+$/);
 const name=["student","instructor"].includes(role)?role+"-"+(role==="student"?learnerPair:"qa-suiteacademic"):"academic-"+role+"-qa";
 const fixture=({author:"author",review:"reviewer",publish:"publisher"})[role];
 const fresh=appointed&&fixture;
 const account=JSON.parse(await readFile(fresh?join(privateDir,"governance",fixture+".json"):join(privateDir,name+".json"),"utf8"));
 assert.equal(account.email,(fresh?"governance-"+fixture+"-qa":name)+"@classroom.example.test");
 const p=await browser.newPage({viewport:{width:1280,height:900}});
 await p.goto(origin+"/login?next="+encodeURIComponent(route));
 await p.getByLabel("Email address",{exact:true}).fill(account.email);
 await p.locator("[name=password]").fill(account.password);
 await btn(p,"Sign in").click();await p.waitForURL(origin+route);
 return p;
}
async function captures(p,role){
 for(const w of [1280,820,390]){
  await p.setViewportSize({width:w,height:900});
  for(const theme of ["light","dark"]){
   await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Horizontal overflow: "+role+" "+w);
   await p.screenshot({path:join(folder,role+"-"+w+"-"+theme+".png"),fullPage:true});
  }
 }
 await p.setViewportSize({width:1280,height:900});
}
try{
 const a=await login("author",desk);
 await btn(a,"New material").click();
 await a.getByLabel("Material type").selectOption("question");
 await a.getByLabel("Title",{exact:false}).first().fill(title);
 await a.getByLabel("Learning objective").fill("Choose an article before a vowel sound.");
 await a.getByLabel("Content source").fill("Original local acceptance example");
 await a.getByLabel("Licence").fill("Local demonstration only");
 await btn(a,"Activities and assessments").click();
 await btn(a,"Edit question").click();await a.getByLabel("Prompt").fill("I carry __ umbrella.");
 await a.getByLabel("Acceptable answers").fill("an");
 await btn(a,"Use this activity").click();await btn(a,"Save draft").click();
 await btn(a,"Submit for review").waitFor();await captures(a,"author");
 await btn(a,"Submit for review").click();await a.getByText("Awaiting review",{exact:true}).waitFor();
 const r=await login("review",desk);await r.getByRole("button",{name:new RegExp(title)}).click();
 await btn(r,"Request changes").waitFor();await captures(r,"reviewer");await r.getByLabel("Changes needed").fill("Clarify the objective.");
 await btn(r,"Request changes").click();await r.getByText("Updates requested",{exact:true}).waitFor();
 await a.reload();await a.getByRole("button",{name:new RegExp(title)}).click();
 await a.getByLabel("Learning objective").fill("Choose an indefinite article before a vowel sound.");
 await btn(a,"Save draft").click();await a.getByText("Private draft",{exact:true}).waitFor();
 await btn(a,"Submit for review").click();await a.getByText("Awaiting review",{exact:true}).waitFor();
 await r.reload();await r.getByRole("button",{name:new RegExp(title)}).click();await btn(r,"Approve content").click();
 await r.getByText("Ready to publish",{exact:true}).waitFor();assert.equal(await btn(r,"Publish edition").count(),0);
 const p=await login("publish",desk);await p.getByRole("button",{name:new RegExp(title)}).click();await btn(p,"Publish edition").waitFor();await captures(p,"publisher");
 await btn(p,"Publish edition").click();await p.getByText("Published",{exact:true}).waitFor();
 const t=await login("instructor",library);await t.getByRole("combobox",{name:"Skill",exact:true}).selectOption("grammar");await btn(t,"Search").click();
 await t.getByRole("button",{name:/Practice resource|Resource.*Introducing yourself/i}).first().click();
 await btn(t,"Copy preparation prompt").waitFor();await captures(t,"teacher");
 const l=await login("student",library);await l.getByLabel("Material type").selectOption("curriculum");await btn(l,"Search").click();
 await l.getByRole("button",{name:/Curriculum.*Introducing yourself/i}).first().waitFor();await captures(l,"learner");
 await l.getByRole("button",{name:/Curriculum.*Introducing yourself/i}).first().click();
 await btn(l,"Start practice").click();await l.getByRole("heading",{name:"Demo: Introducing yourself"}).waitFor();
 await l.getByLabel("We __ classmates.").fill("are");await btn(l,"Save draft").click();await l.getByText("Draft saved.").waitFor();
 await l.reload();assert.equal(await l.getByLabel("We __ classmates.").inputValue(),"are");
 await l.getByLabel("I __ a new student.").fill("am");await btn(l,"Finish practice").click();await l.getByText(/2 of 2 objective/).waitFor();
 await l.goto(origin+library);await l.getByRole("combobox",{name:"Skill",exact:true}).selectOption("listening");await btn(l,"Search").click();
 await l.getByRole("button",{name:/Resource.*Before the seminar/i}).click();await btn(l,"Start practice").click();
 assert.equal(await l.getByText("Listening transcript",{exact:true}).count(),0);
 await btn(l,"Load listening audio").click();await l.locator("audio").waitFor();
 await l.waitForFunction(()=>document.querySelector("audio")?.duration>1);
 await l.getByLabel("Nine thirty").check();await btn(l,"Finish practice").click();await l.getByText("Listening transcript",{exact:true}).click();
 await l.getByText(/Our seminar starts at ten/).waitFor();
 await l.goto(origin+desk);await l.getByRole("alert").waitFor();assert.equal(await btn(l,"New material").count(),0);
 const guest=await browser.newPage();await guest.goto(origin+desk);await guest.getByRole("link",{name:"Sign in to continue"}).waitFor();
 console.log("Academic Chrome journey passed: author correction, review, independent publication, teacher library, learner completion, staff denial, signed-out gate; 30 full-page captures.");
}finally{await browser.close()}
