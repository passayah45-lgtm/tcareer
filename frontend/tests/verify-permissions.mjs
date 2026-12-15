import {secondaryControl} from "./classroom-controls.mjs";
import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {draw,downloadBoard} from "./verify-pages.mjs";

const button=(p,name)=>p.getByRole("button",{name,exact:true});
const notes=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
const saved=p=>p.getByText("All changes saved.",{exact:true}).waitFor();
const signal=p=>p.evaluate(()=>window.__classroomConnections);
const clock=async p=>(await(await p.waitForResponse(r=>r.ok()&&new URL(r.url()).pathname.endsWith("/renew/"))).json()).data.qa_started_at;
async function holdNextEdit(p){
  await p.evaluate(()=>{const s=window.__teachingSocket,send=s.send.bind(s);
    window.__pendingLessonEdit=null;s.send=raw=>{
      if(JSON.parse(raw).update){window.__pendingLessonEdit=()=>{s.send=send;window.__pendingLessonEdit=null;send(raw);};}
      else send(raw);
    };
  });
}
export async function verifyPermissions(t,l,width){
  const folder=join(tmpdir(),"TCareer-Classroom-3C");await mkdir(folder,{recursive:true});
  const media=await signal(t),start=await clock(l);assert.ok(start);
  assert.equal(await (await secondaryControl(l,"Permissions")).count(),0);
  await draw(l,"Rectangle");await notes(t).fill("First page: open collaboration.");
  await notes(l).filter({hasText:"open collaboration"}).waitFor();await saved(l);
  const original=await downloadBoard(l);
  const board=t.getByLabel("Allow learner to edit the whiteboard"),text=t.getByLabel("Allow learner to edit lesson notes");
  await (await secondaryControl(t,"Permissions")).click();assert.ok(await board.isChecked()&&await text.isChecked());
  await holdNextEdit(l);await notes(l).fill("First page: notes in flight.");
  await l.waitForFunction(()=>!!window.__pendingLessonEdit);
  await board.click();
  await l.getByText("Read-only whiteboard",{exact:true}).waitFor();
  await l.evaluate(()=>window.__pendingLessonEdit());await notes(t).filter({hasText:"notes in flight"}).waitFor();
  assert.equal(await board.isChecked(),false);assert.equal(await button(l,"Draw").count(),0);
  await notes(l).fill("First page: learner notes still editable.");await notes(t).filter({hasText:"still editable"}).waitFor();
  const surface=l.locator("canvas.interactive");await surface.scrollIntoViewIfNeeded();const bounds=await surface.boundingBox();
  await l.mouse.move(bounds.x+65,bounds.y+85);await l.mouse.down();await l.mouse.move(bounds.x+130,bounds.y+130);await l.mouse.up();
  await l.keyboard.press("Delete");assert.deepEqual(await downloadBoard(l),original);
  const before=await t.locator("small time[datetime]").getAttribute("datetime");
  await draw(t,"Draw",75);await saved(t);
  await t.waitForFunction(old=>{
    const stamp=document.querySelector("small time[datetime]")?.dateTime;
    return stamp&&stamp!==old;
  },before);
  const stampAfter=await t.locator("small time[datetime]").getAttribute("datetime");
  // The LiveKit authorization heartbeat is unrelated to document delivery.
  await l.waitForFunction(stamp=>document.querySelector("small time[datetime]")?.dateTime===stamp,stampAfter);
  const updated=await downloadBoard(t);assert.ok(!updated.equals(original));
  assert.deepEqual(await downloadBoard(l),updated);
  // Hold a normal learner edit across the teacher's decision.
  await holdNextEdit(l);
  await notes(l).fill("Unshared private draft");await l.waitForFunction(()=>!!window.__pendingLessonEdit);
  await text.click();await l.getByText("Read-only notes",{exact:true}).waitFor();
  await l.evaluate(()=>window.__pendingLessonEdit());
  const draft=l.getByRole("status").filter({hasText:"Some edits were not shared"});await draft.waitFor();
  const [file]=await Promise.all([l.waitForEvent("download"),button(draft,"Download notes (TXT)").click()]);
  const parts=[];for await(const chunk of await file.createReadStream())parts.push(chunk);
  assert.ok(Buffer.concat(parts).toString().includes("Unshared private draft"));
  await button(draft,"Dismiss local copy").click();
  await notes(l).filter({hasText:"still editable"}).waitFor();assert.equal(await notes(l).isEditable(),false);
  await notes(t).fill("First page: teacher explanation.");await notes(l).filter({hasText:"teacher explanation"}).waitFor();
  await t.screenshot({path:join(folder,"teacher-"+width+".png")});await l.screenshot({path:join(folder,"learner-"+width+".png")});
  await button(t,"Close permissions").click();await button(t,"Teaching pages").click();await button(t,"Add page").click();
  for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
  await l.getByText("Read-only whiteboard",{exact:true}).waitFor();assert.equal(await notes(l).isEditable(),false);
  for(const number of [1,2]){
    await button(t,"Teaching pages").click();const drawer=t.getByRole("complementary",{name:"Teaching pages"});
    await drawer.getByRole("button").filter({has:t.getByText(number+". Page "+number,{exact:true})}).click();
    for(const p of [t,l])await p.getByRole("heading",{name:"Page "+number,exact:true}).waitFor();
    if(await drawer.isVisible())await button(drawer,"Close").click();
    await l.getByText("Read-only whiteboard",{exact:true}).waitFor();assert.equal(await notes(l).isEditable(),false);
  }
  assert.equal(await signal(t),media);assert.equal(await clock(t),start);
  if(width===820){
    execFileSync("powershell",["-NoProfile","-File",fileURLToPath(new URL("../../tools/classroom/restart-sync.ps1",import.meta.url))]);
    await saved(l);await notes(t).fill("Teacher after document restart.");
    await notes(l).filter({hasText:"after document restart"}).waitFor();
    assert.equal(await notes(l).isEditable(),false);
    await button(t,"Leave classroom").click();await button(t,"Enter Classroom").click();
    await notes(t).filter({hasText:"after document restart"}).waitFor();assert.equal(await clock(t),start);
  }
  await l.reload();await button(l,"Enter Classroom").click();await l.getByText("Read-only notes",{exact:true}).waitFor();
  assert.equal(await clock(l),start);assert.equal(await notes(l).isEditable(),false);
  await (await secondaryControl(t,"Permissions")).click();await button(t,"Full collaboration").click();
  await l.getByText("Your teacher has enabled whiteboard editing.",{exact:true}).waitFor();
  await text.click();await l.getByText("Read-only notes",{exact:true}).waitFor();
  await draw(l,"Draw",60);await saved(l);assert.ok((await downloadBoard(l)).length>0);
  await button(t,"Read-only mode").click();await l.getByText("Read-only whiteboard",{exact:true}).waitFor();
  const stamp=await l.locator("small time").getAttribute("datetime");
  await button(l,"Save all lesson materials").click();await button(l,"Save all lesson materials").getByText("Already up to date.",{exact:true}).waitFor();
  assert.equal(await l.locator("small time").getAttribute("datetime"),stamp);
  await button(t,"Full collaboration").click();await l.getByText("Your teacher has enabled notes editing.",{exact:true}).waitFor();
  await button(t,"Close permissions").click();
  await draw(l,"Rectangle");await notes(l).fill("Second page: shared again.");await notes(t).filter({hasText:"shared again"}).waitFor();
  await button(l,"Save all lesson materials").click();await saved(l);
  const details=await t.context().newPage();await details.goto(t.url().replace(/classroom$/,""));
  await button(details,"Cancel lesson").click();const dialog=details.getByRole("dialog");await dialog.getByRole("textbox").fill("Disposable permissions test");
  const urgent=dialog.getByRole("checkbox");if(await urgent.count())await urgent.check();await button(dialog,"Confirm cancellation").click();
  await details.getByText("Your lesson is cancelled.",{exact:true}).waitFor();await details.close();
  for(const p of [t,l]){
    await p.goto(p.url().replace(/classroom$/,"materials"));const select=p.getByLabel("Saved teaching page");
    await select.selectOption("1");await p.getByText("First page: teacher explanation.",{exact:true}).waitFor();
    await select.selectOption("2");await p.getByText("Second page: shared again.",{exact:true}).waitFor();
    assert.equal(await p.locator("[contenteditable=true]").count(),0);
  }
  console.log(width,"permissions: independent tools, private draft recovery, shared updates, pages, reentry and authorized archives passed");
}
