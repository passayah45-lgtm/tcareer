import assert from "node:assert/strict";
import {downloadBoard} from "./verify-pages.mjs";
import {execFileSync} from "node:child_process";
import * as Y from "yjs";
import {mkdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";

export async function verifyLearnerText(teacher, learner) {
  const button = (p, name) => p.getByRole("button",{name,exact:true});
  const canvas = learner.locator("canvas.interactive");
  await button(learner,"Text").click();
  await canvas.scrollIntoViewIfNeeded();
  await canvas.click({position:{x:55,y:106}});
  const field=learner.locator("textarea.excalidraw-wysiwyg");
  await field.waitFor();
  const prefix="Practice a sentence together. ".repeat(55);
  // Type into an existing paragraph while the first durable receipt is delayed.
  // Only lengths and timing are observed; no document content is logged.
  await field.fill(prefix);
  await learner.getByText("All changes saved.",{exact:true}).waitFor();
  await holdReceipt(learner);
  const suffix=" Now add an example.".repeat(12), phrase=prefix+suffix;
  await field.press("Control+End");
  await field.pressSequentially(suffix,{delay:10});
  await learner.waitForFunction(()=>!!window.__releaseInkReceipt);
  await learner.evaluate(()=>window.__releaseInkReceipt());
  await button(learner,"Save whiteboard").click();
  await learner.waitForFunction(()=>window.__inkBytes.length>=2);
  const sizes = await learner.evaluate(()=>window.__inkBytes);
  console.log("Learner typing update sizes (bytes only)",sizes);
  assert.ok(sizes.every(n=>n<=65536),"ordinary whiteboard typing exceeded the sync limit");
  await learner.getByText("All changes saved.",{exact:true}).waitFor();
  const booking=new URL(learner.url()).pathname.split("/").at(-2);
  assert.match(booking,/^[a-f0-9-]{36}$/);
  const query="import base64;from apps.profiles.classroom_models import TeachingPage;p=TeachingPage.objects.get(room__booking_id='"+booking+"',room__booking__learner__email__startswith='student-qa-movesuite',number=1);print(base64.b64encode(bytes(p.snapshot)).decode())";
  const snapshot=execFileSync("python",["tools/classroom/local.py","django","shell","-c",query],{encoding:"utf8"}).trim();
  const doc=new Y.Doc();
  try {
    Y.applyUpdate(doc,Buffer.from(snapshot,"base64"));
    assert.ok([...doc.getMap("drawing").values()].some(el=>el.type==="text"&&el.originalText===phrase),"learner typed text must be durably saved");
  } finally {doc.destroy();}
  assert.ok((await downloadBoard(teacher)).length);
  const dir=join(tmpdir(),"TCareer-Classroom-7D3");
  await mkdir(dir,{recursive:true});
  await learner.screenshot({path:join(dir,"learner-typing-"+learner.viewportSize().width+".png")});
  console.log("Learner whiteboard typing, direct manual save and PostgreSQL readback verified");
}

async function holdReceipt(learner) {
  await learner.evaluate(() => {
    const socket = window.__teachingSocket, receive = socket.onmessage, send = socket.send.bind(socket);
    window.__inkBytes = [];
    socket.send = frame => {
      const m = JSON.parse(frame);
      if (m.update) window.__inkBytes.push(atob(m.update).length);
      return send(frame);
    };
    socket.onmessage = event => {
      if (!JSON.parse(event.data).ack) return receive.call(socket,event);
      window.__releaseInkReceipt = () => {socket.onmessage=receive;receive.call(socket,event);};
    };
  });
}
export async function verifyLearnerInk(teacher, learner) {
  const button = (p, name) => p.getByRole("button", {name, exact:true});
  await button(learner,"Draw").click();
  await holdReceipt(learner);
  const canvas = learner.locator("canvas.interactive");
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  const x = box.x+50, y = box.y+110;
  await learner.mouse.move(x,y);
  await learner.mouse.down();
  try {
    for(let i=1;i<=160;i++) await learner.mouse.move(x+i,y+Math.sin(i/4)*34);
  } finally {await learner.mouse.up();}
  await learner.waitForFunction(()=>!!window.__releaseInkReceipt);
  await learner.evaluate(()=>window.__releaseInkReceipt());
  await button(learner,"Save whiteboard").click();
  await learner.waitForFunction(()=>window.__inkBytes.length>=2);
  const sizes = await learner.evaluate(()=>window.__inkBytes);
  console.log("Learner freehand update sizes (bytes only)",sizes);
  assert.ok(sizes.every(n=>n<=65536),"ordinary drawing exceeded the synchronization update limit");
  await learner.getByText("All changes saved.",{exact:true}).waitFor();
  await button(teacher,"Download whiteboard (PNG)").waitFor();
  assert.ok((await downloadBoard(teacher)).length);
}
