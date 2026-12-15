import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

export async function verifyCanvas(t,l,width){
  const editor=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
  const text="Vocabulary "+Date.now(),addition=" means a useful word.";
  await editor(t).click();await t.keyboard.press("Control+End");await t.keyboard.press("Enter");
  await t.keyboard.press("Control+b");await t.keyboard.insertText(text);
  await l.locator(".ProseMirror strong").filter({hasText:text}).waitFor();
  await editor(l).click();await l.keyboard.press("Control+End");await l.keyboard.insertText(addition);
  await editor(t).filter({hasText:addition}).waitFor();
  const board=p=>p.getByRole("region",{name:"Shared whiteboard"});
  await board(t).getByRole("button",{name:"Highlight",exact:true}).click();
  const canvas=board(t).locator("canvas.interactive");
  await board(l).locator("canvas.interactive").scrollIntoViewIfNeeded();
  await canvas.scrollIntoViewIfNeeded();const box=await canvas.boundingBox();assert.ok(box);
  const pixels=()=>Array.from(document.querySelectorAll('[aria-label="Shared whiteboard"] canvas')).filter(c=>!c.classList.contains("interactive")).map(c=>c.toDataURL()).join(",");
  const before=await l.evaluate(pixels),dy=80+Math.floor(Math.random()*60);
  await t.mouse.move(box.x+70,box.y+dy);await t.mouse.down();
  await t.mouse.move(box.x+145,box.y+dy+25,{steps:8});await t.mouse.up();
  await t.getByRole("button",{name:"Save whiteboard",exact:true}).click();
  try{await l.waitForFunction(old=>Array.from(document.querySelectorAll('[aria-label="Shared whiteboard"] canvas')).filter(c=>!c.classList.contains("interactive")).map(c=>c.toDataURL()).join(",")!==old,before);}
  catch(e){for(const page of [t,l])console.log("board rendering",await page.evaluate(()=>({layers:Array.from(document.querySelectorAll('[aria-label="Shared whiteboard"] canvas')).map(c=>[c.className,c.width,c.height]),state:document.querySelector('main small')?.textContent})));throw e;}
  await t.getByText("All changes saved.",{exact:true}).waitFor();
  await l.evaluate(()=>window.__teachingSocket.close(4001));
  const parallel=Date.now();
  async function append(p,word){await editor(p).click();await p.keyboard.press("Control+End");await p.keyboard.insertText(word);}
  await Promise.all([append(l," Learner "+parallel),append(t," Teacher "+parallel)]);
  await Promise.all([l,t].map(p=>p.getByRole("button",{name:"Save notes",exact:true}).click()));
  for(const p of [l,t]){
    await editor(p).filter({hasText:"Learner "+parallel}).filter({hasText:"Teacher "+parallel}).waitFor();
    await p.getByText("All changes saved.",{exact:true}).waitFor();
    const stamp=p.locator("small time[datetime]");
    await stamp.waitFor();assert.ok(Number.isFinite(Date.parse(await stamp.getAttribute("datetime"))));
    // Even a clean save must round-trip; a local status toggle alone is insufficient.
    for(const label of ["Save whiteboard","Save all lesson materials"]){
      const ack=p.evaluate(()=>new Promise((resolve,reject)=>{
        const socket=window.__teachingSocket,timer=setTimeout(()=>{socket.removeEventListener("message",heard);reject(Error("No save acknowledgement"));},8000);
        function heard(e){const m=JSON.parse(e.data);if(m.ack&&m.saved_at){clearTimeout(timer);socket.removeEventListener("message",heard);resolve(m.saved_at);}}
        socket.addEventListener("message",heard);
      }));
      await p.getByRole("button",{name:label,exact:true}).click();
      assert.ok(Number.isFinite(Date.parse(await ack)));
      await p.getByText("All changes saved.",{exact:true}).waitFor();
    }
  }
  // Restart only the dedicated local document service. Keep the media processes untouched.
  execFileSync("powershell",["-NoProfile","-File",fileURLToPath(new URL("../../tools/classroom/restart-sync.ps1",import.meta.url))]);
  for(const p of [t,l]){await p.getByText("All changes saved.",{exact:true}).waitFor();await p.getByRole("button",{name:"Leave classroom"}).waitFor();}
  await editor(t).click();await t.keyboard.press("Control+End");await t.keyboard.insertText(" Recovered.");
  await editor(l).filter({hasText:"Recovered."}).waitFor();
  for(const p of [t,l]){
    await p.reload();await p.getByRole("button",{name:"Enter Classroom"}).click();
    await editor(p).filter({hasText:text}).waitFor();await editor(p).filter({hasText:"Recovered."}).waitFor();
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  console.log(width,"two participants: AV, bold text, drawing propagation, sync service restart and reload passed");
}
