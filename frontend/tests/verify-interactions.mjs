import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {presentUntilClosure} from "./verify-screen-share.mjs";
import {draw} from "./verify-pages.mjs";

const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const textbox=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
const figure=(page,name)=>page.locator("figure").filter({has:page.getByText(name,{exact:true})});
export const tinyClips=()=>JSON.parse(execFileSync("python",["tools/classroom/local.py","django","shell","-c",
  "from video_fixtures import clip;import base64,json;print(json.dumps({ext:base64.b64encode(clip(ext)).decode() for ext in ('webm','mp4')}))"],{encoding:"utf8"}).trim().split(/\r?\n/).at(-1));
const lastHand=new WeakMap();
async function sendSignal(p,action){
  const hand=action.endsWith("hand");
  // Model two permitted human actions, not a burst inside the server's 750 ms cooldown.
  if(hand&&lastHand.has(p)){
    const left=750-(performance.now()-lastHand.get(p));
    if(left>0)await new Promise(resolve=>setTimeout(resolve,Math.ceil(left)));
  }
  const [reply]=await Promise.all([p.waitForResponse(r=>r.url().endsWith("/interactions/")&&
    r.request().method()==="POST"&&Boolean(r.request().postDataJSON()?.action)),btn(p,action).click()]);
  assert.equal(reply.status(),200,action+" was not accepted");
  if(hand)lastHand.set(p,performance.now());
}
async function signal(p,action){await btn(p,"Interactions").click();await sendSignal(p,action);}
async function playback(row,name){
  await btn(row,"Open video").click();const video=row.getByLabel(name+" playback",{exact:true});
  await video.waitFor();await video.evaluate(async v=>{
    if(v.readyState<1)await new Promise((resolve,reject)=>{v.addEventListener("loadedmetadata",resolve,{once:true});v.addEventListener("error",reject,{once:true});});
    if(!v.paused||!v.controls||v.duration<2.5||!v.videoWidth)throw Error("Invalid native video state");
    await v.play();v.pause();v.currentTime=1.5;
    await new Promise(resolve=>v.addEventListener("seeked",resolve,{once:true}));
    if(Math.abs(v.currentTime-1.5)>.15)throw Error("Video seek failed");
  });await btn(row,"Close preview").click();
}
export async function verifyInteractions(t,l,width){
  const folder=join(process.env.TCAREER_EVIDENCE_DIR||"D:/T-Career-Development/evidence","classroom-7d4");await mkdir(folder,{recursive:true});
  const start=async p=>(await(await p.waitForResponse(r=>r.ok()&&r.url().endsWith("/renew/"))).json()).data.qa_started_at;
  const original=await start(t);
  for(const [i,p] of [t,l].entries()){
    await draw(p,"Rectangle",65+20*i);await btn(p,"Save whiteboard").click();
    await textbox(p).fill("Lesson work "+i);await btn(p,"Save notes").click();
    await textbox(i?t:l).filter({hasText:"Lesson work "+i}).waitFor();
  }
  await btn(t,"Teaching pages").click();await btn(t,"Add page").click();
  for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
  await (await secondaryControl(t,"Permissions")).click();await btn(t,"Read-only mode").click();await l.getByText("Read-only notes",{exact:true}).waitFor();await btn(t,"Close permissions").click();
  await signal(l,"Raise hand");await btn(t,"Acknowledge hand").waitFor();
  assert.equal(await btn(l,"Acknowledge hand").count(),0);
  await l.context().setOffline(true);
  try{await l.waitForFunction(()=>!navigator.onLine);await btn(t,"Acknowledge hand").waitFor();}
  finally{await l.context().setOffline(false);}
  await l.reload();await btn(l,"Enter Classroom").click();await btn(l,"Leave classroom").waitFor();assert.equal(await start(l),original);
  const learner=figure(l,"Learner Demo (you)");await learner.getByText("Hand raised",{exact:true}).waitFor();
  await sendSignal(t,"Acknowledge hand");await l.getByText("Your teacher acknowledged your raised hand.",{exact:true}).waitFor();
  await learner.getByText("Hand raised",{exact:true}).waitFor({state:"hidden"});
  await signal(l,"Raise hand");await btn(t,"Acknowledge hand").waitFor();await signal(l,"Lower hand");await btn(t,"Acknowledge hand").waitFor({state:"hidden"});
  await signal(t,"Raise hand");await figure(l,"Teacher Demo").getByText("Hand raised",{exact:true}).waitFor();
  await signal(t,"Lower hand");await figure(l,"Teacher Demo").getByText("Hand raised",{exact:true}).waitFor({state:"hidden"});
  await presentUntilClosure(t,l);
  for(const [p,q,label,who] of [[l,t,"Question","Learner Demo"],[t,l,"Understood","Teacher Demo"]]){
    await signal(p,label);const notification=q.getByText(who+": "+label,{exact:true});
    await notification.waitFor();await notification.waitFor({state:"hidden",timeout:6500});
    assert.equal(await btn(t,"Acknowledge hand").count(),0);
  }
  if(width===390||width===1280){
    const p=width===390?l:t;await btn(p,"Interactions").click();await p.screenshot({path:join(folder,"interactions-"+width+".png")});await btn(p,"Close interactions").click();
  }
  for(const p of [t,l]){
    await btn(p,"Chat").click();
    for(const name of ["Attach files","Record voice message","Send"]){
      const b=btn(p,name);assert.ok(await b.evaluate(el=>{const r=el.getBoundingClientRect();return r.bottom<=innerHeight&&r.right<=innerWidth&&el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));}),name+" clipped");
    }
  }
  const clips=tinyClips();
  await l.getByLabel("Choose lesson files").setInputFiles({name:"unsupported.avi",mimeType:"video/avi",buffer:Buffer.from("QA")});
  await l.getByText("Choose a supported file within the upload limit.",{exact:true}).waitFor();
  if(width===820){
    let sent=0;const count=r=>{if(r.method()==="POST"&&r.url().endsWith("/chat/uploads/"))sent++;};
    l.on("request",count);
    try{
      await l.getByLabel("Choose lesson files").evaluate(el=>{
        const mib=new Blob([new Uint8Array(1024*1024)]),transfer=new DataTransfer();
        transfer.items.add(new File([...Array(50).fill(mib),"x"],"Too large.mp4",{type:"video/mp4"}));
        el.files=transfer.files;el.dispatchEvent(new Event("change",{bubbles:true}));
      });
      await l.getByText("Choose a supported file within the upload limit.",{exact:true}).waitFor();
      assert.equal(await l.getByText("Too large.mp4",{exact:true}).count(),0);assert.equal(sent,0);
    }finally{l.off("request",count);}
  }
  for(const [p,q,ext] of [[t,l,"mp4"],[l,t,"webm"]]){
    const filename="Lesson clip."+ext,bytes=Buffer.from(clips[ext],"base64"),caption="Example "+ext;
    const message=p.getByRole("textbox",{name:"Message",exact:true});await message.fill(caption);
    if(ext==="mp4")await p.route("**/chat/uploads/",async r=>{assert.equal((await r.fetch()).status(),201);await r.abort("failed");},{times:1});
    await p.getByLabel("Choose lesson files").setInputFiles({name:filename,mimeType:"video/"+ext,buffer:bytes});
    if(ext==="mp4"){
      await btn(p,"Retry upload").click();
      assert.equal(await p.getByRole("textbox",{name:"Message (Optional)",exact:true}).inputValue(),caption);
    }
    await p.getByText("Ready to send",{exact:true}).waitFor();await btn(p,"Send").click();
    const row=q.getByRole("listitem").filter({has:q.getByText(caption,{exact:true})});await btn(row,"Open video").waitFor();
    assert.equal(await row.locator("video").count(),0);await playback(row,filename);
    const download=q.waitForEvent("download");await btn(row,"Download").click();const parts=[];
    for await(const b of await (await download).createReadStream())parts.push(b);
    assert.deepEqual(Buffer.concat(parts),bytes);
  }
  for(const p of [t,l]){assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await btn(p,"Close chat").click();}
  await btn(t,"Stop sharing").click();
  const detail=await t.context().newPage();await detail.goto(t.url().replace(/\/classroom$/,""));
  await btn(detail,"Cancel lesson").click();const dialog=detail.getByRole("dialog");await dialog.getByRole("textbox").fill("Disposable classroom QA");
  if(await dialog.getByRole("checkbox").count())await dialog.getByRole("checkbox").check();
  const decision=detail.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/actions/"));
  await btn(dialog,"Confirm cancellation").click();
  assert.equal((await decision).status(),200,"Server must acknowledge cancellation before testing classroom revocation");
  for(const p of [t,l]){
    await btn(p,"Leave classroom").waitFor({state:"hidden"});await p.goto(p.url().replace(/classroom$/,"materials"));await btn(p,"Lesson chat history").click();
    for(const ext of ["mp4","webm"])await playback(p.getByRole("listitem").filter({has:p.getByText("Example "+ext,{exact:true})}),"Lesson clip."+ext);
    assert.equal(await btn(p,"Interactions").count(),0);assert.equal(await btn(p,"Attach files").count(),0);
  }
  console.log(width,"restricted learner signals, clock-preserving reentry, screen sharing, two-way video playback/seek/download, retry and private archive passed");
}
