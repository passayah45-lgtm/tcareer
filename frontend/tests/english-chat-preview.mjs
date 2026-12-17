import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createRequire} from "node:module";
import {test} from "node:test";
const {chromium}=createRequire(import.meta.url)("playwright");
const origin="http://localhost:3442", directory="/language-learning/teachers/";
const free=directory+"d993f341-083d-4825-91f0-6d038849f241",paid=directory+"fc15a393-d86e-47bc-b60c-9ea3018722ab";
const inbox="/language-learning/messages",workspace="/instructor/language-teaching";
async function login(page,label,next,alreadyOnLogin=false){
  const profile=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private",label+".json"),"utf8"));
  if(!alreadyOnLogin)await page.goto(origin+"/login?next="+encodeURIComponent(next));
  await page.locator("[name=email]").fill(profile.email);
  await page.locator("[name=password]").fill(profile.password);
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await page.waitForURL(origin+next);
}
for(const width of [1280,390]){
  test("Private conversation and independent profile actions at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    try{
      const page=async()=>await (await browser.newContext({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390})).newPage();
      const learner=await page(), teacher=await page();
      const sent="Demo: Can we practise introductions? "+Date.now(),reply="Demo: Yes, let's practise. "+Date.now();
      await learner.goto(origin+paid);
      await learner.getByRole("button",{name:"Book trial lesson",exact:true}).waitFor();
      assert.ok(await learner.getByRole("button",{name:"Book trial lesson",exact:true}).isDisabled());
      await learner.getByRole("link",{name:"Check availability"}).click();
      await learner.getByText(/This teacher offers paid trials/).waitFor();
      await learner.getByRole("link",{name:"Start chat"}).click();
      await learner.waitForURL("**/login?**");
      await login(learner,"lesson-qa-390",paid+"#chat",true);
      await learner.getByRole("button",{name:"Start chat",exact:true}).waitFor();
      await learner.goto(origin+free);
      await learner.getByRole("link",{name:"Book free trial"}).click();
      await learner.getByText(/Choose a date and time, then review/).waitFor();
      await learner.getByRole("group",{name:/^Preview times for /}).getByRole("button").first().click();
      await learner.getByRole("button",{name:"Review free trial"}).click();
      await learner.getByRole("heading",{name:"Review your free trial"}).waitFor();
      await learner.getByRole("button",{name:"Back to availability"}).click();
      await learner.getByRole("link",{name:"Check availability"}).click();
      assert.equal(await learner.getByText(/Choose a date and time, then review/).count(),0);
      await learner.getByRole("button",{name:"Start chat",exact:true}).click();
      await learner.getByLabel("Your message").fill(sent);
      const thread=learner.url();
      await learner.getByRole("button",{name:"Send message"}).click();
      await learner.getByText(sent,{exact:true}).waitFor();
      await login(teacher,"booking-teacher",workspace);
      await teacher.getByRole("link",{name:"Messages",exact:true}).click();
      await teacher.getByRole("link",{name:/Lesson QA 390.*Unread/}).waitFor();
      await teacher.getByRole("button",{name:"Notifications",exact:true}).click();
      await teacher.getByRole("button").filter({has:teacher.getByText("Lesson QA 390 sent you a message.",{exact:true})}).first().click();
      await teacher.waitForURL(thread);
      await teacher.getByText(sent,{exact:true}).waitFor();
      await teacher.getByLabel("Your message").fill(reply);
      await teacher.getByRole("button",{name:"Send message"}).click();
      await teacher.getByText(reply,{exact:true}).waitFor();
      await learner.getByText(reply,{exact:true}).waitFor();
      for(const p of [teacher,learner]) assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await learner.reload();
      await learner.getByText(reply,{exact:true}).waitFor();
      await learner.getByRole("link",{name:"All conversations"}).click();
      await learner.waitForURL(origin+inbox);
      await learner.getByRole("link",{name:/Trial Booking Demo/}).click();
      await learner.waitForURL(thread);
      await learner.getByRole("button",{name:"Account and workspaces",exact:true}).filter({hasText:/^LQ$/}).click();
      await learner.getByRole("button",{name:"Sign out",exact:true}).click();
      await learner.waitForURL(origin+"/login");
      await login(learner,"booking-peer",new URL(thread).pathname);
      await learner.getByRole("alert").filter({hasText:"We couldn't find"}).waitFor();
      assert.equal(await learner.getByText(reply,{exact:true}).count(),0);
      await login(learner,"lesson-qa-390",new URL(thread).pathname);
      await learner.getByText(reply,{exact:true}).waitFor();
    }finally{await browser.close();}
  });
}
