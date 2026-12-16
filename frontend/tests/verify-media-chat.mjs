import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {presentUntilClosure} from "./verify-screen-share.mjs";

const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const box=(p,attached=false)=>p.getByRole("textbox",{name:attached?"Message (Optional)":"Message",exact:true});
const entry=(p,text)=>p.getByRole("listitem").filter({has:p.getByText(text,{exact:true})}).last();
const choose=(p,name,mimeType,buffer)=>p.getByLabel("Choose lesson files").setInputFiles({name,mimeType,buffer});
const states=p=>p.evaluate(()=>["Camera","Microphone"].map(label=>document.querySelector('button[aria-label="'+label+'"]')?.getAttribute("aria-pressed")??
  [...document.querySelectorAll("button")].find(b=>b.title===label||b.textContent.trim()===label)?.getAttribute("aria-pressed")));
async function voice(p,peer,label){
  const before=await states(p);assert.ok(before.every(x=>["true","false"].includes(x)));
  await btn(p,"Record voice message").click();await btn(p,"Start recording").click();
  await p.getByText("Recording 0:01",{exact:true}).waitFor();await btn(p,"Stop recording").click();
  const review=p.getByLabel("Review voice recording");await review.waitFor();
  await review.evaluate(a=>a.play());await p.waitForFunction(()=>document.querySelector('audio[aria-label="Review voice recording"]').currentTime>.1);
  await review.evaluate(a=>a.pause());await box(p,true).fill(label);
  if(label==="Learner answer"){
    await p.route("**/chat/uploads/",r=>r.abort("failed"),{times:1});await btn(p,"Send").click();
    await btn(p,"Retry upload").waitFor();assert.equal(await box(p,true).inputValue(),label);
    await review.waitFor();await btn(p,"Retry upload").click();await p.getByText("Ready to send",{exact:true}).waitFor();
    await btn(p,"Retry message").click();
  }else await btn(p,"Send").click();
  const row=entry(peer,label);await btn(row,"Open voice message").click();
  const audio=row.getByLabel("Voice message playback");await audio.waitFor();
  assert.equal(await audio.evaluate(a=>a.paused),true);
  for(let pass=0;pass<2;pass++){
    await audio.evaluate(async a=>{a.currentTime=0;await a.play();});
    await peer.waitForFunction(a=>a.currentTime>.15,await audio.elementHandle());
    await audio.evaluate(a=>a.pause());
  }
  assert.deepEqual(await states(p),before);
}
export async function verifyMediaChat(t,l,width){
  const dir=join(process.env.TCAREER_EVIDENCE_DIR||"D:/T-Career-Development/evidence","classroom-7d3");
  await mkdir(dir,{recursive:true});
  await presentUntilClosure(t,l);
  for(const [p,role] of [[t,"teacher"],[l,"learner"]]){
    await btn(p,"Chat").click();await btn(p,"Attach files").waitFor();await btn(p,"Record voice message").waitFor();
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    if((role==="teacher"&&width===1280)||(role==="learner"&&width===390))
      await p.screenshot({path:join(dir,role+"-composer-"+width+".png")});
  }
  const doc=execFileSync("python",["-c","from reportlab.pdfgen.canvas import Canvas;import io,sys;b=io.BytesIO();c=Canvas(b);c.drawString(60,720,'Demo lesson worksheet');c.showPage();c.save();sys.stdout.buffer.write(b.getvalue())"]);
  const png=Buffer.from(await l.evaluate(()=>{const c=document.createElement("canvas");c.width=c.height=32;
    c.getContext("2d").fillRect(0,0,16,16);return c.toDataURL().split(",")[1];}),"base64");
  await box(t).fill("Practice worksheet");
  await t.route("**/chat/uploads/",async route=>{const stored=await route.fetch();assert.equal(stored.status(),201);await route.abort("failed");},{times:1});
  await choose(t,"Worksheet.pdf","application/pdf",doc);await btn(t,"Retry upload").waitFor();
  assert.equal(await box(t,true).inputValue(),"Practice worksheet");await btn(t,"Retry upload").click();
  await t.getByText("Ready to send",{exact:true}).waitFor();await btn(t,"Send").click();
  const pdf=entry(l,"Practice worksheet");await btn(pdf,"Preview").click();
  const pageImage=pdf.getByRole("img",{name:"Worksheet.pdf page 1",exact:true});await pageImage.waitFor();
  await pageImage.evaluate(async i=>{await i.decode();if(!i.naturalWidth)throw Error("Empty PDF preview");});
  const download=l.waitForEvent("download");await btn(pdf,"Download").click();const chunks=[];
  for await(const v of await (await download).createReadStream())chunks.push(v);
  assert.deepEqual(Buffer.concat(chunks),doc);await btn(pdf,"Close preview").click();
  await choose(l,"Diagram.png","image/png",png);await l.getByText("Ready to send",{exact:true}).waitFor();await btn(l,"Send").click();
  const diagram=entry(t,"Diagram.png");await btn(diagram,"Preview").click();await diagram.getByRole("img",{name:"Diagram.png",exact:true}).waitFor();await btn(diagram,"Close preview").click();
  await btn(l,"Record voice message").click();await btn(l,"Start recording").click();await btn(l,"Stop recording").waitFor();
  await btn(l,"Discard").click();assert.equal(await l.getByLabel("Review voice recording").count(),0);
  const office=JSON.parse(execFileSync(process.env.TCAREER_QA_OFFICE_PYTHON||"python",["tools/classroom/office_fixtures.py"],{encoding:"utf8"}));
  await t.getByLabel("Choose lesson files").setInputFiles(Object.entries(office).map(([ext,v])=>({name:"Practice."+ext,mimeType:"application/octet-stream",buffer:Buffer.from(v,"base64")})));
  await t.getByText("Ready to send",{exact:true}).nth(2).waitFor();await btn(t,"Send").click();
  for(const [ext,v] of Object.entries(office)){
    const file=l.getByText("Practice."+ext,{exact:true}).locator("..");
    const down=l.waitForEvent("download");await btn(file,"Download").click();const parts=[];
    for await(const ch of await (await down).createReadStream())parts.push(ch);
    assert.deepEqual(Buffer.concat(parts),Buffer.from(v,"base64"));
  }
  await voice(t,l,"Teacher pronunciation");
  await btn(l,"Close chat").click();await btn(l,"Microphone").click();await btn(l,"Chat").click();
  assert.equal((await states(l))[1],"false");
  await voice(l,t,"Learner answer");
  for(const p of [t,l])await btn(p,"Close chat").click();
  await l.waitForFunction(()=>document.querySelector('video[aria-label="Live shared screen"]')?.currentTime>.2);
  await btn(t,"Stop sharing").click();
  const details=await t.context().newPage();await details.goto(t.url().replace(/\/classroom$/,""));
  await btn(details,"Cancel lesson").click();const dialog=details.getByRole("dialog");await dialog.getByRole("textbox").fill("Disposable materials verification");
  if(await dialog.getByRole("checkbox").count())await dialog.getByRole("checkbox").check();
  const decision=details.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/actions/"));
  await btn(dialog,"Confirm cancellation").click();const response=await decision;
  assert.ok(response.ok(),"Cancellation must commit before checking revocation; status "+response.status());
  for(const p of [t,l]){
    await btn(p,"Leave classroom").waitFor({state:"hidden"});
    await p.goto(p.url().replace(/classroom$/,"materials"));await btn(p,"Lesson chat history").click();
    const row=entry(p,"Practice worksheet");await btn(row,"Preview").click();await row.getByRole("img",{name:"Worksheet.pdf page 1",exact:true}).waitFor();
    const v=entry(p,"Teacher pronunciation");await btn(v,"Open voice message").click();
    await v.getByLabel("Voice message playback").evaluate(a=>a.play());
    assert.equal(await btn(p,"Attach files").count(),0);
  }
  console.log(width,"both composers, PDF and image, upload retry, both real browser synthetic-mic recordings, remote playback, screen sharing and read-only archive verified");
}
