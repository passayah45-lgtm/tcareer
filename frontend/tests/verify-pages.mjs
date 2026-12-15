import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {execFileSync} from "node:child_process";
import * as Y from "yjs";

// Only inspect this run's disposable fixture. Never log document contents.
function stored(p,number,expected){
  const id=new URL(p.url()).pathname.split("/").at(-2);assert.match(id,/^[a-f0-9-]{36}$/);
  const code="from apps.profiles.classroom_models import TeachingPage;import json,base64;print(json.dumps([(p.number,p.revision,base64.b64encode(bytes(p.snapshot)).decode()) for p in TeachingPage.objects.filter(room__booking_id='"+id+"',room__booking__learner__email__startswith='student-qa-movesuite',deleted_at=None)]))";
  const rows=JSON.parse(execFileSync("python",["tools/classroom/local.py","django","shell","-c",code],{encoding:"utf8"}));
  const [,revision,snapshot]=rows.find(([n])=>n===number);const d=new Y.Doc();
  try{Y.applyUpdate(d,Buffer.from(snapshot,"base64"));const shapes=[...d.getMap("drawing").values()];
    assert.ok(revision>0&&shapes.length);assert.ok(d.getXmlFragment("notes").toString().includes(expected));
    console.log("Database page",number,"revision",revision,"drawing objects",shapes.length,"unique notes verified");
    return shapes;
  }finally{d.destroy();}
}
async function visibleInk(p){
  await p.waitForFunction(()=>{
    const canvas=document.querySelector("canvas.static");if(!canvas?.width)return false;
    const bytes=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
    for(let i=0;i<bytes.length;i+=4)if(bytes[i+3]>100&&bytes[i]<100&&bytes[i+2]>bytes[i]+35)return true;
    return false;
  },null,{timeout:7000});
}

const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const editor=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
const nav=p=>p.getByRole("complementary",{name:"Teaching pages"});
const title=(p,name)=>p.getByRole("heading",{name,exact:true});
const finalIntro="Introduction example. Keep this on page one";
async function open(p){if(!await nav(p).isVisible())await btn(p,"Teaching pages").click();}
async function close(p){if(await nav(p).isVisible())await btn(nav(p),"Close").click();}
async function checkList(p,names){
  await open(p);
  const row=nav(p).locator("li b");
  await row.filter({hasText:names.at(-1)}).first().waitFor();
  assert.deepEqual(await row.allTextContents(),names.map((name,i)=>(i+1)+". "+name));
  await close(p);
}
async function rename(t,l,old,name){
  await open(t);await btn(nav(t),"Manage "+old).click();await nav(t).getByLabel("Page title").fill(name);
  await btn(nav(t),"Rename").click();await close(t);
  for(const p of [t,l])await title(p,name).waitFor();
}
async function go(t,l,row,name,notes){
  await open(t);await nav(t).getByRole("button").filter({has:t.getByText(row+". "+name,{exact:true})}).click();await close(t);
  for(const p of [t,l]){await title(p,name).waitFor();await editor(p).filter({hasText:notes}).waitFor();}
}
export async function draw(p,tool,offset=0){
  await btn(p,tool).click();
  const surface=p.locator("canvas.interactive");await surface.scrollIntoViewIfNeeded();
  const b=await surface.boundingBox();assert.ok(b);
  const x=b.x+55+offset,y=b.y+82;
  await p.mouse.move(x,y);await p.mouse.down();await p.mouse.move(x+62,y+32,{steps:8});
  if(tool==="Draw"){await p.mouse.move(x,y+64,{steps:8});await p.mouse.move(x,y,{steps:8});}
  await p.mouse.up();
}
export async function downloadBoard(p){
  const [download]=await Promise.all([p.waitForEvent("download"),btn(p,"Download whiteboard (PNG)").click()]);
  const chunks=[];for await(const chunk of await download.createReadStream())chunks.push(chunk);
  const data=Buffer.concat(chunks);assert.equal(data.subarray(0,8).toString("hex"),"89504e470d0a1a0a");return data;
}
async function edits(artist,writer,tool,note){
  const a=await artist.locator("small time").getAttribute("datetime",{timeout:300}).catch(()=>null);
  await Promise.all([draw(artist,tool),editor(writer).fill(note)]);
  await editor(artist).filter({hasText:note}).waitFor();
  await btn(artist,"Text").click();
  const surface=artist.locator("canvas.interactive");await surface.scrollIntoViewIfNeeded();
  const b=await surface.boundingBox();await artist.mouse.click(b.x+48,b.y+175);
  await artist.locator("textarea.excalidraw-wysiwyg").waitFor();await artist.keyboard.insertText(note+" board");await artist.keyboard.press("Escape");
  await btn(artist,"Save whiteboard").click();await btn(writer,"Save notes").click();
  await btn(artist,"Save all lesson materials").click();
  await artist.getByText("All changes saved.",{exact:true}).waitFor();
  await artist.waitForFunction(a=>document.querySelector("small time")?.dateTime!==a,a);
  return downloadBoard(artist);
}
export async function verifyBlankBackground(t,l,width){
  const palette=t.getByRole("group",{name:"Board background"}),cream=btn(palette,"Pale cream");
  await t.route("**/classroom/*/pages/",async route=>{
    if(route.request().method()==="POST"){await route.fulfill({status:503,body:""});return;}
    await route.continue();
  });
  await cream.click();await t.getByText("Something went wrong. Please try again later.",{exact:true}).waitFor();
  assert.equal(await btn(palette,"White").getAttribute("aria-pressed"),"true");
  await t.unroute("**/classroom/*/pages/");
  await cream.click();await t.getByText("Board background saved.",{exact:true}).waitFor();
  await l.waitForFunction(()=>{const c=document.querySelector("canvas.static");return c?.width&&c.getContext("2d").getImageData(3,3,1,1).data.join(",")==="255,246,220,255";});
  const live=await downloadBoard(l);
  for(const p of [t,l]){
    const reader=await p.context().newPage();await reader.goto(p.url().replace(/classroom$/,"materials"));
    const preview=reader.getByRole("img",{name:"Saved shared whiteboard"});await preview.waitFor();
    assert.deepEqual(await preview.evaluate(async img=>{await img.decode();const c=document.createElement("canvas"),ctx=c.getContext("2d");ctx.drawImage(img,0,0);return Array.from(ctx.getImageData(0,0,1,1).data);}),[255,246,220,255]);
    const [file]=await Promise.all([reader.waitForEvent("download"),reader.getByRole("link",{name:"Download whiteboard (PNG)"}).click()]);
    const chunks=[];for await(const chunk of await file.createReadStream())chunks.push(chunk);
    assert.deepEqual(Buffer.concat(chunks),live);await reader.close();
  }
  await btn(palette,"White").click();await t.waitForFunction(()=>document.querySelector('[aria-label="White"]')?.getAttribute("aria-pressed")==="true");
  console.log(width,"blank shared background, failed receipt, retry, neutral reset and both archived PNGs verified");
}
export async function verifyPages(t,l,width){
  const media=await t.evaluate(()=>window.__classroomConnections);
  const clock=async p=>(await (await p.waitForResponse(r=>r.ok()&&new URL(r.url()).pathname.endsWith("/renew/"))).json()).data.qa_started_at;
  const started=await clock(t);
  await title(t,"Page 1").waitFor();
  const palette=t.getByRole("group",{name:"Board background"});
  assert.equal(await l.getByRole("group",{name:"Board background"}).count(),0);
  assert.equal(await btn(palette,"White").getAttribute("aria-pressed"),"true");
  await btn(palette,"Pale blue").focus();await t.keyboard.press("Enter");
  await t.getByText("Board background saved.",{exact:true}).waitFor();
  for(const p of [t,l])await p.waitForFunction(()=>{
    const c=document.querySelector("canvas.static");if(!c?.width)return false;
    return c.getContext("2d").getImageData(3,3,1,1).data.join(",")==="234,244,255,255";
  });
  await open(l);assert.equal(await btn(nav(l),"Add page").count(),0);await close(l);
  await rename(t,l,"Page 1","Introduction");
  await checkList(l,["Introduction"]);
  const surface=t.locator("canvas.interactive");await surface.hover();
  await t.mouse.wheel(0,2200);
  const intro=await edits(t,l,"Draw","Introduction example");
  const corner=await t.evaluate(async encoded=>{
    const blob=await (await fetch("data:image/png;base64,"+encoded)).blob();
    const bmp=await createImageBitmap(blob),c=document.createElement("canvas"),ctx=c.getContext("2d");
    ctx.drawImage(bmp,0,0);bmp.close();return Array.from(ctx.getImageData(0,0,1,1).data);
  },intro.toString("base64"));
  assert.deepEqual(corner,[234,244,255,255]);
  await visibleInk(t);
  const first=stored(t,1,"Introduction example");assert.ok(first[0].y>900,"fixture must draw outside the initial viewport");
  await btn(t,"Save whiteboard").click();await btn(l,"Save notes").click();
  // This case disconnects a clean editor; don't interrupt the manual check itself.
  for(const p of [t,l])await p.getByText("All changes saved.",{exact:true}).waitFor();
  const actions="**/classroom/*/pages/";
  await open(t);await t.route(actions,r=>r.fulfill({status:503,body:""}),{times:1});
  await btn(nav(t),"Add page").click();await btn(nav(t),"Retry adding page").waitFor();
  for(const p of [t,l])await title(p,"Introduction").waitFor();
  const grant="**/classroom/*/document/";
  await l.route(grant,r=>r.fulfill({status:503,body:""}));
  await l.evaluate(()=>window.__teachingSocket.close(4001));
  await l.getByText("Teaching page disconnected. Reconnecting...",{exact:true}).waitFor();
  await editor(l).fill(finalIntro);
  await btn(nav(t),"Retry adding page").click();
  await btn(l,"Retry switch").waitFor();
  assert.equal(await title(l,"Page 2").count(),0);await title(t,"Introduction").waitFor();
  await l.unroute(grant);await btn(l,"Retry switch").click();
  for(const p of [t,l]){await title(p,"Page 2").waitFor();await editor(p).waitFor();assert.equal(await editor(p).textContent(),"");}
  await rename(t,l,"Page 2","Vocabulary");
  assert.equal(await btn(palette,"White").getAttribute("aria-pressed"),"true");
  await checkList(l,["Introduction","Vocabulary"]);
  const vocab=await edits(t,l,"Rectangle","Vocabulary example");
  const second=stored(t,2,"Vocabulary example");
  await go(t,l,1,"Introduction","Keep this on page one");
  assert.deepEqual(stored(t,1,"Keep this on page one"),first);
  for(const p of [t,l])await visibleInk(p);
  await go(t,l,2,"Vocabulary","Vocabulary example");assert.deepEqual(stored(t,2,"Vocabulary example"),second);
  // Delay the real store receipt only on this participant; never synthesize success.
  await l.evaluate(()=>{
    const socket=window.__teachingSocket,receive=socket.onmessage;
    window.__heldReceipts=[];
    socket.onmessage=e=>{if(JSON.parse(e.data).ack)window.__heldReceipts.push(e);else receive.call(socket,e);};
    window.__releaseReceipts=()=>{socket.onmessage=receive;for(const e of window.__heldReceipts)receive.call(socket,e);};
  });
  await open(t);await btn(nav(t),"Add page").click();
  await l.waitForFunction(()=>window.__heldReceipts.length>0);
  for(const p of [t,l]){await title(p,"Vocabulary").waitFor();assert.equal(await title(p,"Page 3").count(),0);}
  await l.evaluate(()=>window.__releaseReceipts());
  for(const p of [t,l])await title(p,"Page 3").waitFor();
  await rename(t,l,"Page 3","Grammar");await checkList(l,["Introduction","Vocabulary","Grammar"]);
  const grammar=await edits(l,t,"Highlight","Grammar example");
  const third=stored(t,3,"Grammar example");
  await go(t,l,1,"Introduction","Keep this on page one");assert.deepEqual(await downloadBoard(l),intro);
  await go(t,l,3,"Grammar","Grammar example");assert.deepEqual(await downloadBoard(t),grammar);
  await go(t,l,2,"Vocabulary","Vocabulary example");assert.deepEqual(await downloadBoard(l),vocab);
  await open(t);await btn(nav(t),"Manage Vocabulary").click();await btn(nav(t),"Duplicate").click();
  for(const p of [t,l])await title(p,"Vocabulary (copy)").waitFor();await close(t);
  await checkList(l,["Introduction","Vocabulary","Grammar","Vocabulary (copy)"]);
  assert.deepEqual(await downloadBoard(l),vocab);
  const copy=await edits(l,t,"Draw","Independent copy");assert.ok(!copy.equals(vocab));
  await open(t);await btn(nav(t),"Manage Vocabulary (copy)").click();await btn(nav(t),"Move page up").click();
  await nav(t).getByRole("button",{name:/3\. Vocabulary \(copy\)/}).waitFor();
  await open(l);await nav(l).getByRole("button",{name:/3\. Vocabulary \(copy\)/}).waitFor();await close(l);
  await checkList(l,["Introduction","Vocabulary","Vocabulary (copy)","Grammar"]);
  const folder=join(tmpdir(),"TCareer-Classroom-3B");await mkdir(folder,{recursive:true});
  const panel=await nav(t).boundingBox(),dock=await t.getByRole("group",{name:"Classroom controls"}).boundingBox();
  assert.ok(panel.y+panel.height<dock.y,"teaching pages must not cover the classroom controls");
  await t.screenshot({path:join(folder,"pages-"+width+".png")});
  await close(t);await btn(t,"Save all lesson materials").click();await t.getByText("All changes saved.",{exact:true}).waitFor();
  assert.equal(await t.evaluate(()=>window.__classroomConnections),media,
    "Teacher signaling changed: "+JSON.stringify(await t.evaluate(()=>window.__qaSignalEvents)));
  assert.equal(await clock(l),started);
  for(const p of [t,l]){await p.reload();await btn(p,"Enter Classroom").click();await title(p,"Vocabulary (copy)").waitFor();
    await editor(p).filter({hasText:"Independent copy"}).waitFor();assert.deepEqual(await downloadBoard(p),copy);}
  for(const [row,name,note,original] of [[1,"Introduction","Keep this on page one",intro],[2,"Vocabulary","Vocabulary example",vocab],[4,"Grammar","Grammar example",grammar],[3,"Vocabulary (copy)","Independent copy",copy]]){
    await go(t,l,row,name,note);for(const p of [t,l])assert.deepEqual(await downloadBoard(p),original);
  }
  await open(t);await btn(nav(t),"Manage Vocabulary (copy)").click();await btn(nav(t),"Delete").click();
  await btn(nav(t),"Confirm removal").click();await close(t);
  for(const p of [t,l]){await title(p,"Introduction").waitFor();await editor(p).filter({hasText:"Keep this on page one"}).waitFor();}
  await checkList(l,["Introduction","Vocabulary","Grammar"]);
  assert.deepEqual(stored(t,1,"Keep this on page one"),first);assert.deepEqual(stored(t,2,"Vocabulary example"),second);assert.deepEqual(stored(t,3,"Grammar example"),third);
  const details=await t.context().newPage();await details.goto(t.url().replace(/\/classroom$/,""));
  await btn(details,"Cancel lesson").click();const dialog=details.getByRole("dialog");
  await dialog.getByRole("textbox").fill("Disposable multipage acceptance");
  const urgent=dialog.getByRole("checkbox");if(await urgent.count())await urgent.check();
  await btn(dialog,"Confirm cancellation").click();await details.getByText("Your lesson is cancelled.",{exact:true}).waitFor();await details.close();
  for(const p of [t,l]){
    const reader=await p.context().newPage();await reader.goto(p.url().replace(/classroom$/,"materials"));
    for(const [label,note,original] of [["1. Introduction",finalIntro,intro],["2. Vocabulary","Vocabulary example",vocab],["3. Grammar","Grammar example",grammar]]){
      await reader.getByLabel("Saved teaching page").selectOption({label});await reader.getByText(note,{exact:true}).waitFor();
      await reader.getByRole("img",{name:"Saved shared whiteboard"}).waitFor();
      assert.ok((await reader.getByRole("link",{name:"Download notes (TXT)"}).getAttribute("download")).includes(label.split(". ")[1]));
      for(const [format,bytes] of [["notes (TXT)",Buffer.from(note)],["whiteboard (PNG)",original]]){
        const [download]=await Promise.all([reader.waitForEvent("download"),reader.getByRole("link",{name:"Download "+format,exact:true}).click()]);
        const chunks=[];for await(const chunk of await download.createReadStream())chunks.push(chunk);assert.deepEqual(Buffer.concat(chunks),bytes);
      }
    }
    assert.equal(await reader.locator("[contenteditable=true],video").count(),0);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await reader.close();
  }
  console.log(width,"two-role page handoff, blocked save/retry, independent duplicate, ordering, archive, reconnect and stable room clock passed");
}
