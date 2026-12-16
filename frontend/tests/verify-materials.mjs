import assert from "node:assert/strict";
const editor=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
const btn=(p,n)=>p.getByRole("button",{name:n,exact:true});
const start=async p=>(await (await p.waitForResponse(r=>r.status()===200&&new URL(r.url()).pathname.endsWith("/renew/"))).json()).data.qa_started_at;
export async function verifyRecovery(t,l,width,cancel=false){
  const original=await start(t);assert.ok(original);
  const marker="Reconnection example "+Date.now();
  const grant="**/classroom/*/document/";
  await t.route(grant,route=>route.fulfill({status:503,body:""}));
  await t.evaluate(()=>window.__teachingSocket.close(4001));
  await t.getByText("Teaching page disconnected. Reconnecting...",{exact:true}).waitFor();
  await editor(t).click();await t.keyboard.press("Control+End");await t.keyboard.press("Enter");await t.keyboard.insertText(marker);
  await t.getByText("Unable to save.",{exact:true}).waitFor();
  assert.equal(await editor(l).filter({hasText:marker}).count(),0);
  await t.unroute(grant);await btn(t,"Retry").click();
  await editor(l).filter({hasText:marker}).waitFor();
  const board=t.getByRole("region",{name:"Shared whiteboard"});
  await board.getByRole("button",{name:"Draw",exact:true}).click();
  const canvas=board.locator("canvas.interactive");
  const previous=await t.locator("small time[datetime]").getAttribute("datetime");
  await canvas.scrollIntoViewIfNeeded();const b=await canvas.boundingBox();assert.ok(b);
  await t.mouse.move(b.x+52,b.y+75);await t.mouse.down();await t.mouse.move(b.x+120,b.y+90,{steps:6});await t.mouse.up();
  // A saved status for the preceding notes is not acknowledgement of this drawing.
  for(const page of [t,l])await page.waitForFunction(prior=>{
    const stamp=document.querySelector("small time[datetime]")?.getAttribute("datetime");
    return stamp&&Date.parse(stamp)>Date.parse(prior);
  },previous);
  await t.getByText("All changes saved.",{exact:true}).waitFor();
  for(const page of [t,l]){
    for(const [label,name] of [["Download whiteboard (PNG)","English-trial-lesson-1-Page 1-whiteboard.png"],["Download notes (TXT)","English-trial-lesson-1-Page 1-notes.txt"]]){
      const control=btn(page,label);
      const [download]=await Promise.all([page.waitForEvent("download"),control.click()]).catch(async error=>{
        console.log(page===t?"Teacher":"Learner",label,"feedback:",await control.locator("xpath=following-sibling::small[1]").textContent());
        throw error;
      });
      assert.equal(download.suggestedFilename(),name);
      const chunks=[];for await(const chunk of await download.createReadStream())chunks.push(chunk);
      const bytes=Buffer.concat(chunks);
      if(name.endsWith(".txt"))assert.ok(bytes.toString("utf8").includes(marker));
      else assert.equal(bytes.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
    }
    await btn(page,"Leave classroom").waitFor();
  }
  const urls=[t.url(),l.url()],contexts=[t.context(),l.context()];
  async function reopen(i){
    const p=await contexts[i].newPage();
    await p.goto(urls[i].split("/").slice(0,-2).join("/"));
    await btn(p,"In progress").click();
    const card=p.getByRole("article").filter({has:p.locator('a[href="'+new URL(urls[i]).pathname+'"]')});
    await card.getByText(/Classroom time remaining: \d+:\d{2}/).waitFor();
    await card.getByRole("link",{name:"Lesson details"}).waitFor();
    await card.getByRole("link",{name:"Rejoin Classroom",exact:true}).click();
    await p.waitForURL(urls[i]);await btn(p,"Enter Classroom").click();
    await editor(p).filter({hasText:marker}).waitFor();assert.equal(await start(p),original);return p;
  }
  const interrupted=p=>p.getByRole("complementary",{name:"Participants"}).getByRole("status").filter({hasText:"Connection interrupted"});
  await l.close();await interrupted(t).waitFor();await btn(t,"Leave classroom").waitFor();
  l=await reopen(1);await t.close();await interrupted(l).waitFor();await btn(l,"Leave classroom").waitFor();
  t=await reopen(0);
  await t.close();await l.close();
  t=await reopen(0);l=await reopen(1);
  await btn(l,"Leave classroom").click();await btn(l,"Enter Classroom").waitFor();
  await l.close();l=await reopen(1);
  if(cancel){
    const panel=await contexts[0].newPage();await panel.goto(urls[0].replace(/\/classroom$/,""));
    await btn(panel,"Cancel lesson").click();const dialog=panel.getByRole("dialog");
    await dialog.getByRole("textbox").fill("Disposable read-only materials test");
    const urgent=dialog.getByRole("checkbox");if(await urgent.count())await urgent.check();
    await btn(dialog,"Confirm cancellation").click();await panel.getByText("Your lesson is cancelled.",{exact:true}).waitFor();
    for(const p of [t,l]){await btn(p,"Leave classroom").waitFor({state:"hidden"});await p.reload();await btn(p,"Test camera").waitFor();
      assert.equal(await btn(p,"Enter Classroom").count(),0);}
    await panel.close();
  }
  for(const [p,i] of [[t,0],[l,1]]){
    const details=new URL(urls[i].replace(/\/classroom$/,""));
    await p.goto(details.origin+details.pathname.split("/").slice(0,-1).join("/"));
    await btn(p,cancel?"Cancelled":"In progress").click();
    const card=p.getByRole("article").filter({has:p.locator('a[href="'+details.pathname+'"]')});
    await card.getByRole("link",{name:"Lesson details"}).waitFor();
    await card.getByRole("link",{name:"Saved materials",exact:true}).click();
    await p.getByRole("img",{name:"Saved shared whiteboard"}).waitFor();
    assert.ok(await p.getByText(marker,{exact:false}).count()>0);
    const png=await p.getByRole("link",{name:"Download whiteboard (PNG)"}).getAttribute("href");
    const txt=await p.getByRole("link",{name:"Download notes (TXT)"}).getAttribute("href");
    assert.ok(await p.evaluate(async([a,b,m])=>(await (await fetch(a)).blob()).type==="image/png"&&(await (await fetch(b)).text()).includes(m),[png,txt,marker]));
    assert.equal(await p.locator("video,[contenteditable=true]").count(),0);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  console.log(width,"learner, teacher and joint tab loss recovered; both clocks, saved notes, PNG and TXT verified",cancel?"after cancellation":"");
}
