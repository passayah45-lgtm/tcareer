import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";

const button=(p,name)=>p.getByRole("button",{name,exact:true});
const state=p=>p.getByRole("region",{name:"Lesson extension"});
const data=async p=>(await(await p.waitForResponse(r=>r.ok()&&new URL(r.url()).pathname.endsWith("/renew/"))).json()).data;
async function notice(locator,foreground,timeout=30000){
  await locator.waitFor({timeout});
  assert.deepEqual(await locator.evaluate(el=>[getComputedStyle(el).color,!!el.querySelector("svg"),!!el.textContent.trim()]),[foreground,true,true]);
}
async function rejoin(p){
  await button(p,"Leave classroom").click();
  await button(p,"Enter Classroom").click();
  await button(p,"Leave classroom").waitFor();
}
export async function verifyExtension(t,l,mode){
  const [a,b]=mode==="learner-accept"||mode==="decline"?[l,t]:[t,l];
  await button(a,"Request extra time").waitFor();
  const first=await data(a),original=Date.parse(first.extension.original_end);
  if(mode==="teacher-accept"){
    await (await secondaryControl(t,"Permissions")).click();await t.getByLabel("Allow learner to edit lesson notes").click();
    await l.getByText("Read-only notes",{exact:true}).waitFor();await button(t,"Close permissions").click();
  }
  for(const p of [a,b])await notice(p.getByRole("status").filter({hasText:/ends in (five minutes|one minute) or less|One minute or less remains/i}),"rgb(134, 32, 44)");
  await button(a,"Request extra time").click();
  if(mode!=="closure"){
    const zone=a===t?"Africa/Conakry":"Asia/Kolkata";
    const local=new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"}).format(original);
    await state(a).getByText("Current end: "+local+" · "+zone,{exact:true}).waitFor();
  }
  await state(a).getByLabel("Extra time").selectOption("15");
  await state(a).getByLabel("Reason").selectOption("internet");
  await button(a,"Request extension").click();
  if(mode==="conflict"){
    await a.getByRole("alert").filter({hasText:"scheduling conflict"}).waitFor();
    assert.equal(await button(b,"Accept extension").count(),0);return;
  }
  await state(a).getByText(/Waiting for/).waitFor();
  await button(b,"Accept extension").waitFor();
  for(const p of [a,b])await notice(state(p).getByRole("status").filter({hasText:"Proposed end:"}),"rgb(114, 68, 9)");
  assert.equal(await button(a,"Accept extension").count(),0);
  if(mode==="expire"){
    for(const p of [a,b]){
      await button(p,"Leave classroom").waitFor({state:"hidden",timeout:310000});
      await p.reload();await p.getByText("This lesson has ended. New classroom entry is closed.").waitFor();
      assert.equal(await button(p,"Enter Classroom").count(),0);
    }return;
  }
  await rejoin(b);await button(b,"Accept extension").waitFor();
  if(mode==="decline"){
    await button(b,"Decline extension").click();
    for(const p of [a,b]){
      await state(p).getByText(/extension was declined/).waitFor();
      assert.equal(await button(p,"Request extra time").count(),0);
      assert.equal(Date.parse((await data(p)).end),original);
    }return;
  }
  const [decision]=await Promise.all([b.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/decision/")),button(b,"Accept extension").click()]);
  assert.equal(decision.status(),200,"acknowledged lease can accept");
  const end=original+15*60000;
  for(const p of [a,b]){
    await state(p).getByText("Lesson extended by 15 minutes.",{exact:true}).waitFor();
    await notice(state(p).getByRole("status").filter({hasText:"Lesson extended by"}),"rgb(20, 88, 49)");
    const server=await data(p);assert.equal(Date.parse(server.end),end);assert.equal(Date.parse(server.access_end),end);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  await rejoin(a);await state(a).getByText("Lesson extended by 15 minutes.").waitFor();
  if(mode==="teacher-accept"){
    await l.getByText("Read-only notes",{exact:true}).waitFor();
    assert.equal(await l.getByRole("textbox",{name:"Shared lesson notes"}).isEditable(),false);
  }
  if(mode!=="closure")return;
  // Real wall time on a normal scheduled booking. No client or server clock override.
  await button(t,"Activities").click();await button(t,"Add activity").click();
  await t.getByRole("textbox",{name:"Activity title",exact:true}).fill("Extension vocabulary");
  for(const [name,value] of [["Word or expression","finish"],["Definition","complete"],["Example sentence","We finish the lesson."]])
    await t.getByRole("textbox",{name,exact:true}).fill(value);
  await button(t,"Save draft").click();await button(t,"Start activity").click();
  await button(l,"Finish flashcards").click();await t.getByText("Submitted",{exact:true}).waitFor();
  await button(t,"End activity").click();await button(t,"End activity").waitFor({state:"hidden"});
  for(const p of [a,b])await button(p,"Close activities").click();
  const warning="Your extended lesson ends in 5 minutes. Please save all lesson materials.";
  for(const p of [a,b])await notice(p.getByText(/Your lesson ends in 10 minutes or less/),"rgb(114, 68, 9)",12*60000);
  for(const p of [a,b])await notice(p.getByText(warning,{exact:true}),"rgb(134, 32, 44)",7*60000);
  await button(l,"Interactions").click();await button(l,"Raise hand").click();
  await button(t,"Acknowledge hand").click();await l.getByText("Your teacher acknowledged your raised hand.",{exact:true}).waitFor();
  await button(l,"Interactions").click();await button(l,"Appreciation").click();
  await t.getByText("Learner Demo: Appreciation",{exact:true}).waitFor();
  const text="Saved during the agreed extension.";
  await button(a,"Chat").click();await a.getByLabel("Message",{exact:true}).fill("Chat during extra time");
  await button(a,"Send").click();await button(b,"Chat").click();await b.getByText("Chat during extra time",{exact:true}).waitFor();
  const clips=(await import("./verify-interactions.mjs")).tinyClips();
  await b.getByLabel("Choose lesson files").setInputFiles({name:"Extra practice.webm",mimeType:"video/webm",buffer:Buffer.from(clips.webm,"base64")});
  await b.getByText("Ready to send",{exact:true}).waitFor();await button(b,"Send").click();await button(a,"Open video").waitFor();
  for(const p of [a,b])await button(p,"Close chat").click();
  await a.getByRole("textbox",{name:"Shared lesson notes"}).fill(text);
  await button(a,"Save notes").click();
  await b.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:text}).waitFor();
  await button(b,"Save whiteboard").click();await button(b,"Save all lesson materials").click();
  await b.getByText("All changes saved.",{exact:true}).waitFor();
  await Promise.all([a,b].map(p=>notice(p.getByText("Your extended lesson ends in one minute or less. Please save all lesson materials.",{exact:true}),"rgb(134, 32, 44)",300000)));
  const seconds=await Promise.all([a,b].map(async p=>{
    const m=(await p.getByText(/elapsed · .* remaining/).textContent()).match(/(\d+):(\d+) remaining/);
    return Number(m[1])*60+Number(m[2]);
  }));
  assert.ok(Math.abs(seconds[0]-seconds[1])<=2&&Math.max(...seconds)<=60);
  await Promise.all([a,b].map(async p=>{
    await button(p,"Leave classroom").waitFor({state:"hidden",timeout:70000});
    assert.ok(Math.abs(Date.now()-end)<6000,"Both clients close at the server deadline, within polling/render latency");
  }));
  for(const p of [a,b]){
    await button(p,"Leave classroom").waitFor({state:"hidden",timeout:315000});
    await p.goto(p.url().replace(/classroom$/,"materials"));
    await p.getByText(text,{exact:true}).waitFor();await p.getByRole("link",{name:"Download notes (TXT)"}).waitFor();
    assert.equal(await p.locator("[contenteditable=true],video").count(),0);
    await button(p,"Lesson chat history").click();await p.getByText("Chat during extra time",{exact:true}).waitFor();
    assert.equal(await p.getByLabel("Message",{exact:true}).count(),0);
    const archive=p.getByRole("region",{name:"Saved activities"});
    await archive.getByRole("button",{name:/Extension vocabulary.*Ended/}).click();
    await archive.getByText("Submitted",{exact:true}).waitFor();
  }
  await (await import("./verify-attendance.mjs")).verifyAttendance(t,l,1280,true);
}
