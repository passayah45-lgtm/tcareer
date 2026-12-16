import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {tinyClips} from "./verify-interactions.mjs";
import {draw,downloadBoard} from "./verify-pages.mjs";

const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const selects=new Set(["Activity type","Question type","Correct answer","Answer release","Your speaking submission"]);
const optional=new Set(["Instructions","Answer explanation","Written feedback"]);
const field=(p,name)=>selects.has(name)?p.getByRole("combobox",{name:new RegExp("^"+name)}):
  name==="Choose lesson files"?p.getByLabel(name,{exact:true}):p.getByRole(name==="Hello"?"radio":"textbox",{
    name:optional.has(name)?name+" (Optional)":name,exact:true});
export async function verifyActivities(t,l,width){
  const folder=join(process.env.TCAREER_EVIDENCE_DIR||"D:/T-Career-Development/evidence","classroom-7e2");
  await mkdir(folder,{recursive:true});
  const clock=async p=>(await(await p.waitForResponse(r=>r.ok()&&r.url().endsWith("/renew/"))).json()).data.qa_started_at;
  const start=await clock(l);assert.ok(start);
  if(width===390){await draw(t,"Rectangle",5);await btn(t,"Save whiteboard").click();}
  await field(t,"Shared lesson notes").fill("We shared this before starting practice.");
  await btn(t,"Save notes").click();
  await field(l,"Shared lesson notes").filter({hasText:"We shared this before starting practice."}).waitFor();
  await (await secondaryControl(t,"Permissions")).click();await btn(t,"Read-only mode").click();
  await l.getByText("Read-only notes",{exact:true}).waitFor();await btn(t,"Close permissions").click();
  await btn(t,"Activities").click();
  async function begin(kind,title,author){
    await field(t,"Activity type").selectOption(kind);await btn(t,"Add activity").click();
    await field(t,"Activity title").fill(title);await field(t,"Instructions").fill("Practice with your partner.");
    if(kind==="grammar"){
      await btn(t,"Save and start").click();
      await t.getByText("Question 1 requires a question.",{exact:true}).waitFor();
      await t.getByText("Question 1 requires at least one acceptable answer.",{exact:true}).waitFor();
      assert.ok(await t.locator('[name="prompt-0"]').evaluate(el=>el===document.activeElement));
      if(width===1280){
        await t.getByText("Question 1 requires at least one acceptable answer.",{exact:true}).scrollIntoViewIfNeeded();
        await t.screenshot({path:join(folder,"grammar-validation.png")});
      }
      await btn(t,"Save draft").click();await t.getByText("Draft saved.",{exact:true}).waitFor();
      if(width===1280)await t.getByRole("region",{name:"Lesson activities"}).screenshot({path:join(folder,"private-draft.png")});
      if(width===1280){
        await t.reload();await btn(t,"Enter Classroom").click();await btn(t,"Leave classroom").waitFor();
        await btn(t,"Activities").click();await t.getByRole("button",{name:/Grammar practice Draft/}).click();
      }
      await btn(t,"Edit draft").click();
      if(width===1280){
        await field(t,"Instructions").fill("Return to this private edit.");
        await btn(t,"Close activities").click();
        await btn(t,"Teaching pages").click();await btn(t,"Add page").click();
        await t.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
        await btn(t,"Teaching pages").click();
        const pages=t.getByRole("complementary",{name:"Teaching pages"});
        await pages.getByRole("button").filter({has:t.getByText("1. Page 1",{exact:true})}).click();await btn(pages,"Close").click();
        await (await import("./verify-screen-share.mjs")).presentUntilClosure(t,l);
        await btn(t,"Stop sharing").click();await btn(t,"Activities").click();
        assert.equal(await field(t,"Instructions").inputValue(),"Return to this private edit.");
      }
      if(width===390){
        await field(t,"Instructions").fill("Unsaved grammar preparation.");
        await btn(t,"Close activities").click();await btn(t,"Chat").click();await btn(t,"Close chat").click();
        await btn(t,"Whiteboard").click();await btn(t,"Lesson notes").click();
        await btn(t,"Leave classroom").click();await btn(t,"Enter Classroom").click();
        await btn(t,"Leave classroom").waitFor();await btn(t,"Activities").click();
        assert.equal(await field(t,"Instructions").inputValue(),"Unsaved grammar preparation.");
        await t.getByText("Unsaved changes",{exact:true}).waitFor();
      }
      const failSave=r=>r.request().method()==="POST"?r.abort("failed"):r.continue();
      await t.route("**/activities/",failSave);
      try{await btn(t,"Save draft").click();await btn(t,"Retry save").waitFor();}
      finally{await t.unroute("**/activities/",failSave);}
      assert.equal(await field(t,"Activity title").inputValue(),title);
      await btn(t,"Retry save").click();await btn(t,"Edit draft").click();
    }
    await author();await btn(t,"Preview").click();
    const preview=t.getByRole("region",{name:"Private learner preview"});
    await preview.getByRole("heading",{name:title,exact:true}).waitFor();
    assert.equal(await btn(preview,"Submit response").count(),0);
    await btn(t,"Return to editing").click();
    if(kind==="grammar"){
      if(width===1280)await t.getByRole("region",{name:"Lesson activities"}).screenshot({path:join(folder,"save-and-start.png")});
      await btn(t,"Save and start").click();await l.getByRole("heading",{name:title,exact:true}).waitFor();
      return;
    }
    await btn(t,"Save draft").click();
    if(kind==="flashcards"){
      await btn(t,"Edit draft").click();await field(t,"Instructions").fill("Take turns explaining each card.");
      await btn(t,"Save draft").click();await t.getByText("Take turns explaining each card.",{exact:true}).waitFor();
      assert.equal(await l.getByRole("heading",{name:title,exact:true}).count(),0);
    }
    await btn(t,"Start activity").click();
    await l.getByRole("heading",{name:title,exact:true}).waitFor();
  }
  async function finish(){
    await l.getByText("Submitted",{exact:true}).waitFor();
    await t.getByText("Submitted",{exact:true}).waitFor();
    await btn(t,"End activity").click();await btn(t,"End activity").waitFor({state:"hidden"});
  }
  await begin("flashcards","Greetings",async()=>{
    await field(t,"Word or expression").fill("Welcome");await field(t,"Definition").fill("A greeting");
    await field(t,"Example sentence").fill("Welcome to class.");
  });
  await btn(l,"Reveal definition").click();await l.getByText("A greeting",{exact:true}).waitFor();
  await l.getByText("Welcome to class.",{exact:true}).waitFor();await btn(l,"Finish flashcards").click();await finish();
  await begin("quiz","Choose the greeting",async()=>{
    await field(t,"Prompt").fill("Which word is a greeting?");await field(t,"Choice 1").fill("Hello");
    await field(t,"Choice 2").fill("Table");await field(t,"Correct answer").selectOption("Hello");
    await field(t,"Answer explanation").fill("Hello greets someone.");
  });
  await field(l,"Hello").check();
  if(width===390){
    for(const p of [t,l])await btn(p,"Close activities").click();
    await btn(t,"Teaching pages").click();await btn(t,"Add page").click();
    for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
    await btn(t,"Teaching pages").click();
    const nav=t.getByRole("complementary",{name:"Teaching pages"});
    await nav.getByRole("button").filter({has:t.getByText("1. Page 1",{exact:true})}).click();
    await btn(nav,"Close").click();
    for(const p of [t,l])await field(p,"Shared lesson notes").filter({hasText:"We shared this before starting practice."}).waitFor();
    await downloadBoard(t);
    for(const p of [t,l])await btn(p,"Activities").click();
    assert.ok(await field(l,"Hello").isChecked(),"page changes must not discard an unsent answer");
  }
  if(width===1280)await l.getByRole("region",{name:"Lesson activities"}).screenshot({path:join(folder,"educational-activity.png")});
  // Lose a committed response, then retry through the ordinary user interface.
  const lostReceipt=async r=>{
    if(r.request().method()!=="POST")return r.continue();
    assert.equal((await r.fetch()).status(),200);await r.abort("failed");
  };
  await l.route("**/activities/",lostReceipt);
  try{await btn(l,"Submit response").click();await l.getByText("Submitted",{exact:true}).waitFor();}
  finally{await l.unroute("**/activities/",lostReceipt);}
  if(width===1280)await l.getByRole("region",{name:"Lesson activities"}).screenshot({path:join(folder,"learner-submission.png")});
  assert.equal(await l.getByText("Hello greets someone.",{exact:true}).count(),0);
  await field(t,"Written feedback").fill("Clear answer.");await btn(t,"Save private feedback").click();
  await btn(t,"Release feedback").click();await l.getByText("Clear answer.",{exact:true}).waitFor();
  await btn(t,"End activity").click();await btn(t,"Release answers").click();await l.getByText("Hello greets someone.",{exact:true}).waitFor();
  await l.context().setOffline(true);try{await l.waitForFunction(()=>!navigator.onLine);}finally{await l.context().setOffline(false);}
  await l.reload();await btn(l,"Enter Classroom").click();await btn(l,"Leave classroom").waitFor();
  assert.equal(await clock(l),start);await btn(l,"Activities").click();
  await l.getByRole("button",{name:/Choose the greeting.*Ended/}).click();
  await l.getByText("Clear answer.",{exact:true}).waitFor();
  await begin("grammar","Grammar practice",async()=>{
    await field(t,"Prompt").fill("She ___ English.");await field(t,"Acceptable answers (one per line)").fill("speaks\n");
    await field(t,"Answer release").selectOption("on_end");
  });
  await field(l,"Your answer").fill("Speaks");
  const offlineWrite=r=>r.request().method()==="POST"?r.abort("failed"):r.continue();
  await l.route("**/activities/",offlineWrite);
  try{await btn(l,"Submit response").click();await btn(l,"Retry submission").waitFor();}
  finally{await l.unroute("**/activities/",offlineWrite);}
  assert.equal(await field(l,"Your answer").inputValue(),"Speaks");
  await btn(l,"Retry submission").click();await finish();
  await l.getByText(/Score: 1 \/ 1/).waitFor();
  await begin("reading","Morning routine",async()=>{
    await field(t,"Passage title").fill("Before work");await field(t,"Reading passage").fill("Ali reads before work.");
    await field(t,"Question type").selectOption("short");await field(t,"Prompt").fill("What does Ali do?");
  });
  await l.getByText("Ali reads before work.",{exact:true}).waitFor();await field(l,"Your answer").fill("Ali reads.");
  await btn(l,"Submit response").click();await finish();
  await begin("speaking","Tell me about your town",async()=>{await field(t,"Speaking topic").fill("Describe your town.");});
  await btn(l,"Chat").click();
  await field(l,"Choose lesson files").setInputFiles({name:"My town.mp4",mimeType:"video/mp4",buffer:Buffer.from(tinyClips().mp4,"base64")});
  await l.getByText("Ready to send",{exact:true}).waitFor();await btn(l,"Send").click();await btn(l,"Close chat").click();
  await field(l,"Your speaking submission").selectOption({label:"My town.mp4"});await btn(l,"Submit response").click();await finish();
  await btn(t,"Open video").waitFor();
  for(const p of [t,l]){
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    assert.ok(await btn(p,"Leave classroom").isVisible());
    await btn(p,"Close activities").click();
    assert.match(await field(p,"Shared lesson notes").textContent(),/shared this before/);
  }
  const detail=await t.context().newPage();await detail.goto(t.url().replace(/\/classroom$/,""));
  await btn(detail,"Cancel lesson").click();const dialog=detail.getByRole("dialog");
  await dialog.getByRole("textbox").fill("Disposable educational activity QA");
  if(await dialog.getByRole("checkbox").count())await dialog.getByRole("checkbox").check();await btn(dialog,"Confirm cancellation").click();
  for(const p of [t,l]){
    await btn(p,"Leave classroom").waitFor({state:"hidden"});
    await p.goto(p.url().replace(/classroom$/,"materials"));
    const region=p.getByRole("region",{name:"Saved activities"});await region.getByRole("button",{name:/Choose the greeting.*Ended/}).click();
    await region.getByText("Clear answer.",{exact:true}).waitFor();await region.getByText(/Score: 1 \/ 1/).waitFor();
    assert.equal(await btn(region,"Submit response").count(),0);
    if(p===l&&width===1280)await region.screenshot({path:join(folder,"saved-activity-results.png")});
  }
  await (await import("./verify-attendance.mjs")).verifyAttendance(t,l,width);
  console.log(width,"five activities, role-scoped content, response recovery, feedback, speaking media and cancelled archive verified");
}
