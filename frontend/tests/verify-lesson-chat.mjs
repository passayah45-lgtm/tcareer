import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {execFileSync} from "node:child_process";

const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const box=p=>p.getByRole("textbox",{name:"Message",exact:true});
const first="Bonjour, learner.\nToday's example: <strong>practice</strong>.";
const reply="Merci! Voici ma réponse.";
export async function checkChat(t,l,width){
  await (await secondaryControl(t,"Permissions")).click();await t.getByLabel("Allow learner to edit the whiteboard").click();await btn(t,"Close permissions").click();
  await l.getByText("Your teacher has disabled whiteboard editing.",{exact:true}).waitFor({state:"attached"});
  await btn(t,"Chat").click();await box(t).fill(first);await box(t).press("Enter");
  await btn(l,"Chat").locator("b").filter({hasText:/^1$/}).waitFor();
  assert.equal(await box(l).count(),0);
  await l.bringToFront();await btn(l,"Chat").click();await l.getByText(first,{exact:true}).waitFor();
  await btn(l,"Chat").locator("b").waitFor({state:"hidden"});
  assert.equal(await l.locator('ol[aria-label="Lesson messages"] p *').count(),0);
  await t.getByText(/· Delivered/).first().waitFor();
  await box(l).fill(reply);await btn(l,"Close chat").click();await btn(l,"Chat").click();assert.equal(await box(l).inputValue(),reply);
  let committed=false;
  const pattern="**/classroom/*/chat/";
  const loseResponse=async route=>{
    if(!committed&&route.request().postDataJSON()?.client_id){const res=await route.fetch();assert.equal(res.status(),201);
      committed=true;await route.abort("failed");}else await route.continue();
  };
  await l.route(pattern,loseResponse);try{await btn(l,"Send").click();await btn(l,"Retry message").waitFor();}
  finally{await l.unroute(pattern,loseResponse);}
  await btn(l,"Retry message").click();await t.getByText(reply,{exact:true}).waitFor();
  assert.equal(await t.getByText(reply,{exact:true}).count(),1);
  const id=new URL(t.url()).pathname.split("/").at(-2);assert.match(id,/^[a-f0-9-]{36}$/);
  const code="from apps.profiles.classroom_models import ClassroomMessage;print(list(ClassroomMessage.objects.filter(room__booking_id='"+id+"',room__booking__learner__email__startswith='student-qa-movesuite').order_by('sequence').values_list('sequence',flat=True)))";
  assert.deepEqual(JSON.parse(execFileSync("python",["tools/classroom/local.py","django","shell","-c",code],{encoding:"utf8"})),[1,2]);
  assert.ok(await l.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await l.getByRole("region",{name:"Classroom chat",exact:true}).getByRole("alert").waitFor({state:"hidden"});
  for(const p of [t,l]){
    const panel=await p.getByRole("region",{name:"Classroom chat",exact:true}).boundingBox();
    const dock=await p.getByRole("group",{name:"Classroom controls"}).boundingBox();
    assert.ok(panel.y>=0&&panel.y+panel.height<=dock.y,"chat must not cover the toolbar");
  }
  const dir=join(tmpdir(),"TCareer-Classroom-7D2");await mkdir(dir,{recursive:true});await l.screenshot({path:join(dir,"chat-"+width+".png")});
  for(const p of [t,l])await btn(p,"Close chat").click();
  await (await secondaryControl(t,"Permissions")).click();await t.getByLabel("Allow learner to edit the whiteboard").click();await btn(t,"Close permissions").click();
  await l.getByText("Your teacher has enabled whiteboard editing.",{exact:true}).waitFor({state:"attached"});
  console.log(width,"lesson chat: native presentation, locked board, Unicode, recipient receipt, unread, lost-response retry and two durable rows verified");
}
export async function checkChatArchive(page){
  await btn(page,"Lesson chat history").click();
  await page.getByText(first,{exact:true}).waitFor();await page.getByText(reply,{exact:true}).waitFor();
  assert.equal(await box(page).count(),0);
}
export async function checkChatReentry(t,l){
  const clock=async p=>(await(await p.waitForResponse(r=>r.ok()&&r.url().endsWith("/renew/"))).json()).data.qa_started_at;
  const started=await clock(t);
  const pages=t.getByRole("complementary",{name:"Teaching pages"});
  await btn(l,"Chat").click();await box(l).fill("Unsent practice sentence");await btn(l,"Close chat").click();
  for(const number of [2,1]){
    await btn(t,"Teaching pages").click();
    await pages.getByRole("button").filter({has:t.getByText(number+". Page "+number,{exact:true})}).click();
    await btn(pages,"Close").click();
    await l.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page "+number}).waitFor();
    await btn(l,"Chat").click();assert.equal(await box(l).inputValue(),"Unsent practice sentence");await btn(l,"Close chat").click();
  }
  await l.reload();await btn(l,"Enter Classroom").click();
  await l.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page 1"}).waitFor();
  await btn(l,"Chat").click();await l.getByText(first,{exact:true}).waitFor();await l.getByText(reply,{exact:true}).waitFor();
  await btn(l,"Close chat").click();assert.ok(started);assert.equal(await clock(l),started);
  console.log("Unsent draft survived page navigation; learner reentry restored chat, page and original clock");
}
