import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";

const button=(p,name)=>p.getByRole("button",{name,exact:true});
// Delay transport, not persistence: only a real PostgreSQL receipt can finish the button.
async function holdUpdates(p){
  await p.evaluate(()=>{
    const socket=window.__teachingSocket,native=socket.send,buffer=[];
    socket.send=function(data){if(JSON.parse(data).update)buffer.push(data);else native.call(this,data);};
    window.__releaseUpdates=()=>{socket.send=native;for(const data of buffer)native.call(socket,data);};
  });
}
export async function verifyStudio(t,l,width){
  const evidence=join(process.env.TCAREER_EVIDENCE_DIR||tmpdir(),"classroom-bcg");
  await mkdir(evidence,{recursive:true});
  for(const [p,peer] of [[t,l],[l,t]]){
    await p.getByText("All changes saved.",{exact:true}).waitFor();
    const dock=p.getByRole("group",{name:"Classroom controls"}),more=button(p,"More options");
    if(width>860){
      const tops=await dock.getByRole("button").evaluateAll(bs=>bs.map(b=>Math.round(b.getBoundingClientRect().top)));
      assert.ok(Math.max(...tops)-Math.min(...tops)<=2,"desktop controls must share a row");
      await button(p,"Full screen").focus();
      for(const control of await dock.getByRole("button").all()){
        await control.focus();
        const name=await control.evaluate(b=>b.dataset.tip||b.title||b.getAttribute("aria-label"));
        await dock.getByRole("tooltip",{name,exact:true}).waitFor();
      }
      const whiteboard=button(p,"Whiteboard");
      await whiteboard.hover();await dock.getByRole("tooltip",{name:"Whiteboard",exact:true}).waitFor();
      if(p===t)await p.screenshot({path:join(evidence,"whiteboard-hover.png")});
      await button(p,"Camera").focus();await p.keyboard.press("Shift+Tab");
      assert.equal(await button(p,"Microphone").evaluate(b=>b===document.activeElement),true);
      await dock.getByRole("tooltip").filter({hasText:/Turn microphone (on|off)/}).waitFor();
      await p.screenshot({path:join(evidence,(p===t?"teacher":"learner")+"-toolbar.png")});await p.keyboard.press("Escape");
      assert.equal(await dock.getByRole("tooltip").count(),0);
    }else{
      await more.click();await button(p,"Device settings").waitFor();
      if(width===390&&p===t)await p.screenshot({path:join(evidence,"mobile-tools.png")});
      await more.click();await button(p,"Device settings").waitFor({state:"hidden"});
    }
    const base=await p.evaluate(()=>{window.__initialDocSocket=window.__teachingSocket;return window.__classroomConnections;});
    await (await secondaryControl(p,"Participants")).click();
    await p.getByRole("complementary",{name:"Participants"}).waitFor({state:"hidden"});
    await (await secondaryControl(p,"Participants")).click();
    await button(p,"Lesson notes").click();
    const editor=p.getByRole("textbox",{name:"Shared lesson notes"});
    const marker="Classroom practice "+Date.now();
    const grant="**/classroom/*/document/";
    let release;
    const failure=new Promise(resolve=>{release=resolve;});
    await p.route(grant,async r=>{await failure;await r.fulfill({status:503,body:""});});
    await p.evaluate(()=>window.__teachingSocket.close(4001));
    await p.getByText("Teaching page disconnected. Reconnecting...",{exact:true}).waitFor();
    await editor.fill(marker);
    const all=button(p,"Save all lesson materials");
    await all.click();
    await all.filter({hasText:"Saving..."}).waitFor();assert.ok(await all.isDisabled());
    release();
    await all.filter({hasText:"Save failed. Retry"}).waitFor();
    await p.getByText("Whiteboard is saved. Retry notes.",{exact:true}).waitFor();
    assert.equal(await peer.getByText(marker,{exact:true}).count(),0);
    await p.unroute(grant);await all.click();
    await all.filter({hasText:"All lesson materials saved."}).waitFor();
    await peer.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:marker}).waitFor();
    const stamp=p.locator("small time[datetime]"),before=await stamp.getAttribute("datetime");
    for(const name of ["Save notes","Save whiteboard","Save all lesson materials"]){
      const b=button(p,name);
      await b.evaluate(el=>{el.click();el.click();});
      await b.filter({hasText:"Already up to date."}).waitFor();
      assert.equal(await stamp.getAttribute("datetime"),before);
    }
    for(const material of ["notes","whiteboard"]){
      await holdUpdates(p);
      if(material==="notes"){
        await editor.click();await p.keyboard.press("End");await p.keyboard.insertText(" - speaking practice");
      }else{
        await button(p,"Whiteboard").click();await button(p,"Draw").click();
        const canvas=p.locator("canvas.interactive");await canvas.scrollIntoViewIfNeeded();
        const box=await canvas.boundingBox();assert.ok(box);
        const x=box.x+box.width*.35,y=box.y+box.height*.40;
        await p.mouse.move(x,y);await p.mouse.down();await p.mouse.move(x+30,y+18,{steps:5});
        await p.mouse.move(x+65,y-15,{steps:5});await p.mouse.up();
      }
      const b=button(p,"Save "+material);await b.click();
      await b.filter({hasText:"Saving..."}).waitFor();assert.ok(await b.isDisabled());
      await b.evaluate(el=>{el.click();el.click();});
      await p.evaluate(()=>window.__releaseUpdates());
      await b.filter({hasText:material==="notes"?"Notes saved.":"Whiteboard saved."}).waitFor();
      assert.notEqual(await stamp.getAttribute("datetime"),before);
      await b.filter({hasText:"Save "+material}).waitFor({timeout:5000});
    }
    await button(p,"Whiteboard").click();
    const stable=await p.evaluate(()=>{window.__initialDocSocket=window.__teachingSocket;return window.__classroomConnections;});
    await button(p,"Lesson notes").click();await button(p,"Whiteboard").click();
    const viewport=p.viewportSize();
    await p.setViewportSize({width:viewport.height,height:viewport.width});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await p.setViewportSize(viewport);
    await button(p,"Full screen").focus();await p.keyboard.press("Enter");
    await button(p,"Exit full screen").waitFor();await button(p,"Exit full screen").click();
    await button(p,"Full screen").waitFor();
    assert.ok(await p.evaluate(()=>window.__teachingSocket===window.__initialDocSocket));
    assert.equal(stable,base);assert.equal(await p.evaluate(()=>window.__classroomConnections),base);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  const output=join(tmpdir(),"TCareer-Classroom-3A");await mkdir(output,{recursive:true});
  await button(t,"Whiteboard").click();
  await t.screenshot({path:join(output,"classroom-"+width+".png")});
  console.log(width,"independent saved receipts, unchanged timestamp, interrupted save, retry, panels and responsive layout passed");
}
