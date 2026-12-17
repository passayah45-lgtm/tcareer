import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3491"), root=origin+"/language-learning";
const pair=process.env.PILOT_TEST_PAIR||"qa-suitepilotproof";
assert.match(pair,/^qa-suite(?:pilotproof[a-z0-9]*|[0-9a-f]{8}clock)$/);
const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-"+pair+".json"),"utf8"));
assert.equal(account.email,"student-"+pair+"@classroom.example.test");
const evidence=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(evidence);
const browser=await chromium.launch({channel:"chrome"});
try {
 const p=await browser.newPage({viewport:{width:1280,height:900}}),btn=name=>p.getByRole("button",{name,exact:true});
 const capture=async tag=>{
   for(const width of [1280,820,390])for(const theme of ["light","dark"]){
     await p.setViewportSize({width,height:900});await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
     await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
     await p.evaluate(()=>document.fonts.ready);
     assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),tag+" overflow "+width);
     await p.screenshot({path:join(evidence,tag+"-"+width+"-"+theme+".png"),fullPage:true});
   }
 };
 await p.goto(origin+"/login?next=/language-learning/plan");
 await p.getByLabel("Email address",{exact:true}).fill(account.email);
 await p.locator("[name=password]").fill(account.password);await btn("Sign in").click();
 const cards=p.getByRole("navigation",{name:"Weekly learning records"});
 await cards.waitFor();assert.equal(await cards.getByRole("link").count(),3);
 const weekly=await cards.getByRole("link").evaluateAll(els=>els.map(a=>a.href));
 for(const [i,url] of weekly.entries()){
   await p.goto(url);await p.getByText(["No recorded study days this week.","No activities first completed this week.","No vocabulary reviews this week."][i],{exact:false}).first().waitFor();
 }
 await p.goto(root+"/curriculum");
 await p.getByLabel("Material type").selectOption("curriculum");
 await p.getByLabel("CEFR level").selectOption("A1");await btn("Search").click();
 await p.getByRole("button",{name:/Pilot demo: A1 everyday English/i}).click();
 await btn("Follow this curriculum").click();await p.getByRole("link",{name:"Continue learning",exact:true}).click();
 await p.getByText(/finished in 0 of 6 modules/).waitFor();
 await p.goto(root+"/practice?category=grammar");
 await p.getByRole("combobox",{name:"Level",exact:true}).selectOption("A1");
 const card=p.getByRole("article").filter({has:p.getByRole("heading",{name:/Pilot demo: A morning routine/i})});
 await card.getByText("2 of 2 assessed attempts available.").waitFor();await card.getByRole("button",{name:"Open practice"}).click();
 const first=p.getByRole("textbox",{name:/Every morning, Lina/}),second=p.getByRole("textbox",{name:/Does Lina/});
 await first.fill("Every morning, Lina starts at eight.");await second.fill("leave");await btn("Save draft").click();
 await p.getByText("Draft saved.").waitFor();const draft=p.url();
 await p.goto(root+"/continue");await p.getByRole("link",{name:/Resume .*morning routine/i}).click();await p.waitForURL(draft);assert.equal(p.url(),draft);
 assert.match(await first.inputValue(),/^Every morning/);await btn("Finish practice").click();
 await p.getByText("Needs correction",{exact:true}).waitFor();await p.getByText("Look at the subject.",{exact:true}).waitFor();
 assert.equal(await p.getByText("Accepted answer",{exact:true}).count(),0);await capture("withheld-result");
 await btn("Practise again").click();await first.fill("starts");await second.fill("leave");await btn("Finish practice").click();
 await p.getByText("2 of 2 objective answers correct.").waitFor();assert.equal(await p.getByText("Accepted answer",{exact:true}).count(),2);
 await capture("released-result");await p.goto(root+"/plan");await p.getByText(/finished in 1 of 6 modules/).waitFor();
 await cards.getByRole("link",{name:/Finished activities/}).click();await p.getByText(/Followed curriculum: Pilot demo: A1 everyday English/).waitFor();
 await capture("finished-history");await p.getByRole("link",{name:"Attempt history"}).click();await p.getByText("Attempt history across all weeks").waitFor();
 await p.getByRole("link",{name:"Review activity"}).nth(1).waitFor();assert.equal(await p.getByRole("link",{name:"Review activity"}).count(),2);
 console.log("Passed: pilot curriculum, three empty cards, saved draft and resume, two attempts, withheld and released keys, distinct completion and both source submissions.",evidence);
} finally {await browser.close()}
