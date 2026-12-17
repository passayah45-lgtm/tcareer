import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3489"),root=origin+"/language-learning";
const examples=["illustrate","contrast","qualify","justify","infer","suggest","introduce","clarify","summarise","restate","compare","explain","describe"];
const browser=await chromium.launch({channel:"chrome"});
try{
 const page=await browser.newPage({viewport:{width:390,height:844}});
 const u=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suiteadvancedtest.json"),"utf8"));
 assert.equal(u.email,"student-qa-suiteadvancedtest@classroom.example.test");
 const btn=name=>page.getByRole("button",{name,exact:true});
 await page.goto(origin+"/login?next=/language-learning/plan");
 await page.getByLabel("Email address",{exact:true}).fill(u.email);
 await page.locator("[name=password]").fill(u.password);await btn("Sign in").click();
 await page.getByText("Add a personal word",{exact:true}).click();
 const term=page.getByLabel("Word or expression",{exact:true});
 for(const word of examples){
   await term.fill("QA archive: "+word);await page.getByLabel("Meaning",{exact:true}).fill("Disposable example for reviewing "+word+".");
   await btn("Add word").click();
   await page.waitForFunction(()=>document.querySelector('input[name="word"]')?.value==="");
 }
 for(let review=0;review<examples.length;review++){
   await btn("Reveal meaning").click();await btn("Good").click();
   await page.getByText("Recall recorded.",{exact:true}).waitFor();
 }
 await page.goto(root+"/vocabulary");
 await page.getByLabel("Vocabulary view").selectOption("history");
 const nav=page.getByRole("navigation",{name:"Result pages"});
 await nav.waitFor();
 assert.equal(await page.getByText(/Self-reported recall:/).count(),12);
 const first=await page.locator("li h2").allTextContents();
 await nav.getByRole("button",{name:"Next"}).click();
 await page.getByText(/2 of \d+/).waitFor();
 const second=await page.locator("li h2").allTextContents();
 assert.ok(second.length>0&&second.every(item=>!first.includes(item)));
 await nav.getByRole("button",{name:"Previous"}).click();
 await page.getByText(/1 of \d+/).waitFor();
 assert.deepEqual(await page.locator("li h2").allTextContents(),first);
 console.log("Passed: persisted multipage recall history, next/previous, distinct page contents on mobile.");
} finally{await browser.close();}
