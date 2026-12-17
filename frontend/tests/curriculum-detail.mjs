import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const before=process.argv.includes("--before"), origin=previewOrigin(before?"http://localhost:3491":"http://localhost:3493");
const evidence=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(evidence);
const b=await chromium.launch({channel:"chrome"});
try{
 for(const role of ["student","instructor"]){
  const pair=process.env.PILOT_TEST_PAIR||"qa-suitepilotproof";
  assert.match(pair,/^qa-suitepilotproof[a-z0-9]*$/);
  const account=role+"-"+pair;
  const user=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",account+".json"),"utf8"));
  assert.equal(user.email,account+"@classroom.example.test");
  const p=await b.newPage({viewport:{width:1280,height:900}});
  await p.goto(origin+"/login?next=/language-learning/curriculum");
  await p.getByLabel("Email address",{exact:true}).fill(user.email);
  await p.locator("[name=password]").fill(user.password);
  const btn=name=>p.getByRole("button",{name,exact:true});
  await btn("Sign in").click();
  await p.getByLabel("Material type").selectOption("curriculum");
  await p.getByLabel("CEFR level").selectOption("A1");
  await btn("Search").click();
  await p.getByRole("button",{name:/Pilot demo: A1 everyday English/i}).click();
  await p.getByRole("heading",{name:"Pilot demo: A1 everyday English",exact:true}).waitFor();
  if(!before){
   assert.equal(await p.getByRole("progressbar").count(),role==="student"?1:0);
   if(role==="student"){
    await p.getByRole("link",{name:"Continue learning",exact:true}).waitFor();
    await p.getByRole("link",{name:"Review practice",exact:true}).first().waitFor();
    await btn("Start practice").first().waitFor();
   }
   const about=p.locator("summary",{hasText:"About this material"});
   await about.focus();await p.keyboard.press("Enter");
   await p.getByText(/Internal QA evaluation only/).waitFor();
   await p.keyboard.press("Enter");
  }
  for(const width of [1280,820,390])for(const theme of ["light","dark"]){
   await p.setViewportSize({width,height:900});await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await p.evaluate(t=>{document.documentElement.classList.toggle("dark",t==="dark");window.scrollTo(0,0)},theme);
   await p.evaluate(()=>document.fonts.ready);
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await p.screenshot({path:join(evidence,[before?"before":"after","curriculum",role,width,theme].join("-")+".png"),fullPage:true});
  }
  if(!before&&role==="student"){
   await p.getByRole("link",{name:"Review practice",exact:true}).first().click();
   await p.getByText("Accepted answer",{exact:true}).first().waitFor();
   if(process.argv.includes("--draft")){
    assert.notEqual(pair,"qa-suitepilotproof","Use a new disposable learner for writing.");
    const openModules=async()=>{
     await p.goto(origin+"/language-learning/curriculum");
     await p.getByLabel("Material type").selectOption("curriculum");
     await p.getByLabel("CEFR level").selectOption("A1");await btn("Search").click();
     await p.getByRole("button",{name:/Pilot demo: A1 everyday English/i}).click();
     const moduleRow=p.getByRole("listitem").filter({has:p.getByRole("heading",{name:/Introducing yourself/i})});
     await moduleRow.waitFor();return moduleRow;
    };
    const moduleRow=await openModules(),resume=moduleRow.getByRole("link",{name:"Resume practice"});
    if(await resume.count())await resume.click();else await moduleRow.getByRole("button",{name:"Start practice"}).click();
    const reflection=p.getByRole("textbox",{name:"Your reflection"}),sample="Hello, my name is Alex. What is your name?";
    await reflection.fill(sample);await btn("Save draft").click();await p.getByText("Draft saved.",{exact:true}).waitFor();
    const draft=p.url();await (await openModules()).getByRole("link",{name:"Resume practice"}).click();
    await p.waitForURL(draft);assert.equal(await reflection.inputValue(),sample);
   }
  }
  await p.context().close();
 }
 console.log("Two-role curriculum detail checked:",before?"before":"after",evidence);
}finally{await b.close()}
