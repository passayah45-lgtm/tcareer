import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3481"),browser=await chromium.launch({channel:"chrome"});
try{
 const p=await browser.newPage({viewport:{width:390,height:844}});
 const c=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suiteacademic.json"),"utf8"));
 const library="/language-learning/curriculum",pattern="**/api/v1/english/study/academic/library/?*";
 await p.route(pattern,route=>route.abort("failed"));
 await p.goto(origin+"/login?next="+library);await p.locator("[name=email]").fill(c.email);await p.locator("[name=password]").fill(c.password);
 await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+library);
 const alert=p.getByRole("alert").filter({hasText:"reach T-Career"});await alert.waitFor();assert.match(await alert.innerText(),/reach T-Career/);
 assert.equal(await p.getByText("No published materials match these filters.").count(),0);
 await p.unroute(pattern);const retry=alert.getByRole("button",{name:"Retry"});await retry.focus();await retry.press("Enter");
 await p.getByRole("button",{name:/Demo: A change of plan/}).waitFor();
 const skill=p.getByRole("combobox",{name:"Skill",exact:true});await skill.focus();await skill.press("End");await skill.press("Tab");
 assert.equal(await skill.inputValue(),"pronunciation");
 await p.getByLabel("Topic",{exact:true}).fill("no-local-demo-topic-matches-this");
 await p.getByRole("button",{name:"Search",exact:true}).press("Enter");
 await p.getByText("No published materials match these filters.").waitFor();
 await p.goto(origin+"/language-learning/academic");const denial=p.getByRole("alert").filter({hasText:"Access restricted"});await denial.waitFor();assert.equal(await denial.getByRole("button",{name:"Retry"}).count(),0);
 console.log("Mobile Chrome: recoverable failure, keyboard retry, labelled keyboard filter, genuine empty results and permission denial passed.");
}finally{await browser.close()}
