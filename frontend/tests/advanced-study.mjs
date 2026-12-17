import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const before=process.argv.includes("--before");
const origin=previewOrigin(before?"http://localhost:3483":"http://localhost:3485");
const evidence=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(evidence,"Use the project development storage shell.");
const browser=await chromium.launch({channel:"chrome"});
try {
 for(const [role,route] of [["student","/language-learning/plan"],["instructor","/instructor/language-teaching/dashboard"]]){
  const ctx=await browser.newContext();
  const p=await ctx.newPage();
  const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-qa-suiteacademic.json"),"utf8"));
  assert.equal(account.email,role+"-qa-suiteacademic@classroom.example.test");
  await p.goto(origin+"/login?next="+encodeURIComponent(route));
  await p.getByLabel("Email address",{exact:true}).fill(account.email);
  await p.locator("[name=password]").fill(account.password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  await p.waitForURL(origin+route);
  if(role==="student")await p.getByRole("heading",{name:"Study priorities"}).waitFor();
  else await p.getByText("Upcoming lessons",{exact:true}).first().waitFor();
  if(!before&&role==="student"){
   await p.getByRole("heading",{name:"Today’s practice"}).waitFor();
   await p.getByText("Weekly targets",{exact:true}).click();
   await p.getByLabel("Study days per week (optional)").fill("4");
   await p.getByRole("button",{name:"Save study targets"}).click();
   await p.getByText("Study targets saved.",{exact:true}).waitFor();
   await p.reload();
   await p.getByText("Weekly targets",{exact:true}).click();
   assert.equal(await p.getByLabel("Study days per week (optional)").inputValue(),"4");
   await p.getByText("Weekly targets",{exact:true}).click();
   await p.getByText("Add a personal word",{exact:true}).click();
   const term="Demo phrase "+Date.now();
   await p.getByLabel("Word or expression",{exact:true}).fill(term);
   await p.getByLabel("Meaning",{exact:true}).fill("An original example for local study.");
   await p.getByRole("button",{name:"Add word",exact:true}).click();
   await p.getByText("Word added.",{exact:true}).waitFor();
   await p.getByRole("button",{name:"Reveal meaning"}).focus();
   await p.keyboard.press("Enter");
   await p.getByRole("button",{name:"Good",exact:true}).click();
   await p.getByText("Recall recorded.",{exact:true}).waitFor();
   await p.getByText("Add a personal word",{exact:true}).click();
  }
  for(const width of [1280,820,390]){
   await p.setViewportSize({width,height:900});
   for(const theme of ["light","dark"]){
    await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
    await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    await p.evaluate(async()=>{if(document.activeElement instanceof HTMLElement)document.activeElement.blur();window.scrollTo({top:0,behavior:"instant"});await document.fonts.ready;await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),role+" overflow at "+width);
    await p.screenshot({path:join(evidence,[before?"before":"after",role,width,theme].join("-")+".png"),fullPage:true});
   }
  }
  await ctx.close();
 }
 console.log("Learner and teacher Chrome checks passed; evidence:",evidence);
} finally {await browser.close()}
