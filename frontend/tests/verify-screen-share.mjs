import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {checkChat,checkChatArchive,checkChatReentry} from "./verify-lesson-chat.mjs";
const button=(page,name)=>page.getByRole("button",{name,exact:true});
async function receive(page,color="green"){
  await page.waitForFunction(expected=>{
    const video=document.querySelector('video[aria-label="Live shared screen"]');
    if(!video?.videoWidth||video.currentTime<.2)return false;
    const canvas=document.createElement("canvas");canvas.width=canvas.height=4;
    const ctx=canvas.getContext("2d");ctx.drawImage(video,0,0,4,4);
    const [r,g,b]=ctx.getImageData(1,1,1,1).data;
    return expected==="red"?r>145&&r>g*1.4&&r>b*1.3:g>145&&g>r*1.4&&g>b*1.3;
  },color,{timeout:20000});
}
async function source(page){
  const tab=await page.context().newPage();await tab.setContent('<title>T-Career QA presentation</title><body style="background:#15bd48;color:white"><h1>Local classroom presentation test</h1></body>');
  await page.bringToFront();
  return tab;
}
async function share(page){
  const tab=await source(page);
  await button(page,"Share screen").click();await button(page,"Stop sharing").waitFor({timeout:25000});
  return tab;
}
export async function presentUntilClosure(sender,viewer){
  await share(sender);await receive(viewer);
  await sender.evaluate(()=>{window.__qaPresentedTrack=document.querySelector('video[aria-label="Live shared screen"]').srcObject.getVideoTracks()[0];});
}
export async function checkClosed(sender,viewer){
  await sender.waitForFunction(()=>window.__qaPresentedTrack?.readyState==="ended");
  for(const p of [sender,viewer])await p.locator('video[aria-label="Live shared screen"]').waitFor({state:"hidden"});
}
export async function verifyScreenShare(t,l,width){
  const dir=join(tmpdir(),"TCareer-Classroom-7D1");await mkdir(dir,{recursive:true});
  // Negative presentation only: no stream or media grant is fabricated. All
  // successful cases below use native capture and decoded remote pixels.
  await t.evaluate(()=>{
    const media=navigator.mediaDevices,own=Object.getOwnPropertyDescriptor(media,"getDisplayMedia");
    window.__qaRestoreCapture=()=>{if(own)Object.defineProperty(media,"getDisplayMedia",own);else delete media.getDisplayMedia;};
    Object.defineProperty(media,"getDisplayMedia",{configurable:true,value:()=>Promise.reject(new DOMException("Denied","NotAllowedError"))});
  });
  try{
    await button(t,"Share screen").click();await t.getByText("Screen sharing did not start. Choose Share screen to select a source.").waitFor();
    await t.evaluate(()=>Object.defineProperty(navigator.mediaDevices,"getDisplayMedia",{configurable:true,value:undefined})&&undefined);
    const unavailable=button(t,"Screen sharing unavailable");await unavailable.waitFor();
    assert.ok(await unavailable.evaluate(el=>{
      const r=el.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
      return el.contains(hit);
    }),"permission feedback must not cover the Share screen control");
    await unavailable.click();await t.getByText(/This browser can view a shared screen/).waitFor();
  }finally{await t.evaluate(()=>window.__qaRestoreCapture());}
  const pair=[t,l],tabs=await Promise.all(pair.map(source));
  const route="**/presentation/";let release;
  const waiting=new Promise(resolve=>{release=resolve;});let arrived=0;
  const rendezvous=async r=>{if(++arrived===2)release();await waiting;await r.continue();};
  for(const p of pair)await p.route(route,rendezvous);
  const outcomes=pair.map(p=>p.waitForResponse(r=>r.url().endsWith("/presentation/")));
  try{
    await Promise.all(pair.map(p=>button(p,"Share screen").click()));
    const codes=(await Promise.all(outcomes)).map(r=>r.status());
    assert.deepEqual([...codes].sort(),[204,409]);const i=codes.indexOf(204);
    await receive(pair[1-i]);await button(pair[i],"Stop sharing").click();
    for(const p of pair)await p.locator('video[aria-label="Live shared screen"]').waitFor({state:"hidden"});
    console.log(width,"simultaneous native captures: one accepted, one declined");
  }finally{release();for(const p of pair)await p.unroute(route,rendezvous);for(const tab of tabs)await tab.close();}
  for(const [sender,viewer] of [[t,l],[l,t]]){
    const tab=await share(sender);await receive(viewer);
    if(sender===t)await viewer.screenshot({path:join(dir,"presentation-"+width+".png")});
    await button(viewer,"Share screen").click();await viewer.getByText("Your lesson partner is currently sharing their screen.").waitFor();
    assert.ok(await viewer.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    if(sender===t){
      await checkChat(t,l,width);await receive(viewer);
      await button(viewer,"Expand shared screen").click();
      await viewer.waitForFunction(()=>document.fullscreenElement?.getAttribute("aria-label")==="Shared screen");
      await viewer.evaluate(()=>document.exitFullscreen());
      const stats=limit=>sender.evaluate(async cap=>{
        const track=document.querySelector('video[aria-label="Live shared screen"]').srcObject.getVideoTracks()[0];
        const source=window.__classroomPeers.flatMap(pc=>pc.getSenders()).find(s=>s.track?.id===track.id);
        if(!source)throw Error("Missing screen RTP sender");
        if(cap){const config=source.getParameters();for(const enc of config.encodings)enc.maxBitrate=cap;await source.setParameters(config);}
        const reports=[...(await source.getStats()).values()].filter(s=>s.type==="outbound-rtp"&&s.kind==="video");
        return {bytes:reports.reduce((a,s)=>a+s.bytesSent,0),size:[track.getSettings().width,track.getSettings().height],
          fps:track.getSettings().frameRate,ceiling:source.getParameters().encodings.map(e=>e.maxBitrate)};
      },limit);
      const start=Date.now(),first=await stats(0);await new Promise(r=>setTimeout(r,2500));const last=await stats(0);
      console.log("Screen RTP",first.size,first.fps,"fps; caps",first.ceiling,"static slide kbps",Math.round((last.bytes-first.bytes)*8/(Date.now()-start)));
      await stats(160000);await tab.evaluate(()=>{document.body.style.background="#bd3015";});
      await receive(viewer,"red");
      await tab.evaluate(()=>{document.body.style.background="#15bd48";});
      await receive(viewer);
      await button(sender,"Microphone").click();await button(sender,"Camera").click();await receive(viewer);
      await button(sender,"Camera").click();await button(sender,"Microphone").click();
      await button(viewer,"Lesson notes").click();await viewer.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page 1"}).waitFor();
      await button(viewer,"View shared screen").click();await receive(viewer);
      await tab.close();
    }else{
      await button(viewer,"Leave classroom").click();await viewer.reload();await button(viewer,"Enter Classroom").click();await receive(viewer);
      await button(sender,"Stop sharing").click();await tab.close();
    }
    for(const page of [t,l]){await page.getByRole("region",{name:"Shared screen",exact:true}).waitFor({state:"hidden"});
      await page.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page 1"}).waitFor();}
  }
  const interrupted=await share(t);await receive(l);
  try{await t.context().setOffline(true);
    await t.getByRole("button",{name:"Stop sharing",exact:true}).waitFor({state:"hidden",timeout:15000});
  }finally{await t.context().setOffline(false);await interrupted.close();}
  await l.locator('video[aria-label="Live shared screen"]').waitFor({state:"hidden"});
  // Reenter explicitly if the browser lost its media session. Returning must
  // restore teaching materials but never reacquire the screen capture.
  await t.reload();await button(t,"Enter Classroom").click();
  await t.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page 1"}).waitFor();
  assert.equal(await t.locator('video[aria-label="Live shared screen"]').count(),0);
  await checkChatReentry(t,l);
  await share(t);await receive(l);
  const details=await t.context().newPage();await details.goto(t.url().replace(/\/classroom$/,""));
  await button(details,"Cancel lesson").click();const dialog=details.getByRole("dialog");
  await dialog.getByRole("textbox").fill("Disposable presentation check");
  if(await dialog.getByRole("checkbox").count())await dialog.getByRole("checkbox").check();
  await button(dialog,"Confirm cancellation").click();
  for(const page of [t,l]){
    await button(page,"Leave classroom").waitFor({state:"hidden"});
    const reader=await page.context().newPage();await reader.goto(page.url().replace(/classroom$/,"materials"));
    for(const n of [1,2,3]){await reader.getByLabel("Saved teaching page").selectOption({label:n+". Page "+n});
      await reader.getByText("Lesson page "+n,{exact:true}).waitFor();
      await reader.getByRole("img",{name:"Saved shared whiteboard"}).waitFor();}
    assert.equal(await reader.locator("video").count(),0);
    await checkChatArchive(reader);
  }
  console.log(width,"bidirectional native tab capture, cancellation and shared materials verified");
}
