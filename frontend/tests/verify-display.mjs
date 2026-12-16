import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
const button=(p,name)=>p.getByRole("button",{name,exact:true});
async function measured(label,fn){const start=performance.now();await fn();console.log(label,"ms",Math.round(performance.now()-start));}
export async function verifyDisplay(t,l,width,baseline){
 const folder=join(process.env.TCAREER_EVIDENCE_DIR,"display");await mkdir(folder,{recursive:true});
 const stage=t.getByRole("region",{name:"Trial classroom"}),chat=t.getByRole("region",{name:"Classroom chat"});
 await measured("Chat open",async()=>{await button(t,"Chat").click();await chat.getByRole("textbox",{name:"Message"}).fill("Unsent practice");});
 await measured("Chat close",async()=>{await button(chat,"Close chat").click();await chat.waitFor({state:"hidden"});});
 await measured("Activities open",async()=>{await button(t,"Activities").click();await t.getByRole("heading",{name:"Lesson activities"}).waitFor();});await button(t,"Close activities").click();
 const notes=t.getByRole("textbox",{name:"Shared lesson notes"});await button(t,"Lesson notes").click();
 await measured("Notes sync",async()=>{await notes.fill("Shared layout practice");await l.waitForFunction(()=>document.querySelector('[aria-label="Shared lesson notes"]')?.textContent?.includes("Shared layout practice"));});
 if(width===1280){
  await button(t,"Whiteboard").click();
  await measured("Whiteboard draw to peer render",async()=>{await (await import("./verify-pages.mjs")).draw(t,"Draw");
    await l.waitForFunction(()=>{const c=document.querySelector("canvas.static");if(!c)return false;const d=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
      for(let i=0;i<d.length;i+=4)if(d[i+3]>100&&d[i]<100&&d[i+2]>d[i]+35)return true;return false;});});
  await measured("Screen share to decoded remote pixels",()=>import("./verify-screen-share.mjs").then(m=>m.presentUntilClosure(t,l)));
  if(!baseline){assert.equal(await l.getByText("No screen is being shared.",{exact:true}).isVisible(),false);await l.screenshot({path:join(folder,"presentation-live.png")});}
  await button(t,"Stop sharing").click();await l.getByRole("region",{name:"Shared screen"}).waitFor({state:"hidden"});
  console.log("Post-capture teacher visibility",await t.evaluate(()=>document.visibilityState));
  for(const tab of t.context().pages())if(tab!==t&&await tab.title()==="T-Career QA presentation")await tab.close();
  await t.bringToFront();console.log("Teacher visibility before measurements",await t.evaluate(()=>document.visibilityState));
  await (await import("./verify-page-latency.mjs")).measureSwitches(t,l);
  await button(t,"Lesson notes").click();await notes.fill("Shared layout practice");
 }
 if(baseline)return;
 const choose=async(p,label)=>{await button(p,"Classroom display").click();const select=p.getByLabel("Classroom layout");await select.evaluate(el=>el.addEventListener("change",()=>{const began=performance.now();window.__displayPaint=null;requestAnimationFrame(()=>requestAnimationFrame(()=>{window.__displayPaint=Math.round(performance.now()-began);}));},{once:true}));await select.selectOption(label);await button(p,"Close display settings").click();console.log("Layout change to frame (ms)",label,await p.evaluate(()=>window.__displayPaint));};
 const state=await t.evaluate(()=>{window.__displaySocket=window.__teachingSocket;return window.__classroomConnections;});
 await measured("Conversation layout",()=>choose(t,"conversation"));assert.equal(await stage.getAttribute("data-layout"),"conversation");
 assert.equal(await l.getByRole("region",{name:"Trial classroom"}).getAttribute("data-layout"),"teaching");
 await button(t,"Classroom display").click();await measured("Theme switch",async()=>{await t.getByLabel("Classroom appearance").selectOption("dark");assert.equal(await stage.getAttribute("data-theme"),"dark");});await button(t,"Close display settings").click();
 const elapsed=async()=>{const m=(await t.getByText(/^QA lesson: .*elapsed/).innerText()).match(/(\d+):(\d+) elapsed/);return +m[1]*60 + +m[2];};const began=await elapsed();
 for(const layout of ["conversation","presentation","teaching"]){await choose(t,layout);
   await button(t,"Chat").click();assert.equal(await chat.getByRole("textbox",{name:"Message"}).inputValue(),"Unsent practice");
   const send=await button(chat,"Send").boundingBox();assert.ok(send&&send.x>=0&&send.x+send.width<=width+1&&send.y>=0&&send.y+send.height<=850);
   if(width>=960){const tiles=await t.getByRole("complementary",{name:"Participants"}).boundingBox(),box=await chat.boundingBox();assert.ok(tiles&&box&&tiles.x+tiles.width<=box.x+2);}
   if(layout==="conversation"&&width===1280){await button(l,"Camera").click();const remote=t.locator("figure[data-self=false]");await remote.getByText(/Camera off/).waitFor();const large=await remote.boundingBox(),self=await t.locator("figure[data-self=true]").boundingBox();assert.ok(large.width>self.width*2&&large.height>self.height*2);}
   if(layout==="conversation"||width===390)await t.screenshot({path:join(folder,width+"-"+layout+".png")});
   if(layout==="conversation"&&width===1280)await button(l,"Camera").click();
   await button(chat,"Close chat").click();
   if(layout==="presentation")await t.getByText("No screen is being shared.",{exact:true}).waitFor();
 }
 assert.ok(await elapsed()>=began,"Layout selection must not restart the timer");
 assert.equal(await notes.innerText(),"Shared layout practice");
 assert.ok(await t.evaluate(n=>window.__displaySocket===window.__teachingSocket&&n===window.__classroomConnections,state));
 assert.equal(await l.getByRole("region",{name:"Trial classroom"}).getAttribute("data-theme"),"light");
 await l.screenshot({path:join(folder,width+"-teaching-light.png")});
 await choose(t,"conversation");await t.reload();await button(t,"Enter Classroom").click();await button(t,"Leave classroom").waitFor();
 assert.equal(await stage.getAttribute("data-layout"),"conversation");assert.equal(await stage.getAttribute("data-theme"),"dark");
 await choose(t,"teaching");await notes.filter({hasText:"Shared layout practice"}).waitFor();console.log("Independent display settings, media, document continuity, chat geometry and drafts verified",width);
}
