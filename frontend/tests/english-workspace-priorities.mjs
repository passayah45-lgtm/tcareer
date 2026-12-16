// Mutating test: use only the dedicated automation learner and restore its original sequence.
import {chromium} from "playwright";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
const origin="http://localhost:3467",path="/language-learning/plan";
const browser=await chromium.launch({channel:"chrome"});
try{
 const p=await browser.newPage({viewport:{width:390,height:850},colorScheme:"dark"});
 const user=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-moveeduauto.json"),"utf8"));
 await p.goto(origin+"/login?next="+encodeURIComponent(path));await p.locator("[name=email]").fill(user.email);
 await p.locator("[name=password]").fill(user.password);await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+path);
 const order=p.getByRole("list",{name:"Priority order"}), names=async()=>await order.locator("li").allTextContents();
 const skill=n=>p.getByRole("checkbox",{name:n,exact:true});
 await p.getByRole("heading",{name:"Study priorities"}).waitFor();
 const original=await names();
 const save=async()=>{const res=p.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/english/study/plan/"));
  await p.getByRole("button",{name:"Save priorities"}).click();assert.equal((await res).status(),200);
  await p.getByRole("status").filter({hasText:"Learning plan updated."}).waitFor();};
 try{
  for(const n of ["Speaking","Grammar"])await skill(n).check();
  const current=await names();const i=current.indexOf("Grammar");assert.ok(i>=0&&current.length>=2);
  const target=i===0?1:i-1;[current[i],current[target]]=[current[target],current[i]];
  const move=p.getByRole("button",{name:i===0?"Move grammar later":"Move grammar earlier"});
  await move.focus();await move.press("Enter");assert.deepEqual(await names(),current);await save();
  await p.reload();await skill("Grammar").waitFor();assert.deepEqual(await names(),current);
  assert.equal(await skill("Speaking").isChecked(),true);
  console.log("Keyboard reorder and persisted sequence passed.");
 }finally{
  for(const n of await names())await skill(n).uncheck();
  for(const n of original)await skill(n).check();await save();
  await p.reload();await skill("Grammar").waitFor();assert.deepEqual(await names(),original);
 }
}finally{await browser.close()}
