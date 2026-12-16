import assert from "node:assert/strict";

export async function verifyPresence(t,l,width){
  const other=p=>p.getByRole("complementary",{name:"Participants"}).locator("figure").nth(1);
  const status=p=>other(p).getByRole("status");
  const wait=(p,s)=>status(p).filter({hasText:s}).waitFor({timeout:25000});
  const button=(p,name)=>p.getByRole("button",{name,exact:true});
  const enter=async p=>{await button(p,"Enter Classroom").click();await button(p,"Leave classroom").waitFor();};
  const clock=async p=>{
    const m=(await p.getByText(/^QA lesson: .*elapsed/).innerText()).match(/(\d+):(\d+) remaining/);
    return Number(m[1])*60+Number(m[2]);
  };
  await t.getByText(/^QA lesson: .*elapsed/).waitFor();
  const initial=await clock(t);
  const serverStart=async p=>{
    const response=await p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/renew/")&&r.status()===200);
    const start=(await response.json()).data.qa_started_at;assert.ok(start);return start;
  };
  const original=await serverStart(t);
  assert.equal(await serverStart(l),original);
  if(initial<=625&&initial>315){
    for(const p of [t,l]){
      await p.getByText("Ten minutes or less remain in your lesson.",{exact:true}).waitFor();
      assert.equal(await p.getByRole("button",{name:/exten(d|sion)/i}).count(),0);
    }
    console.log(width,"ten-minute information visible to both roles without an extension action");
  }
  for(const [actor,viewer] of [[t,l],[l,t]]){
    await wait(viewer,"Here");
    for(const [key,off,on] of [["Camera","Camera off","Camera on"],["Microphone","Microphone muted","Microphone on"]]){
      const control=button(actor,key);
      if(await control.getAttribute("aria-pressed")!=="true")await control.click();
      await other(viewer).getByText(on,{exact:false}).waitFor();
      await control.click();await other(viewer).getByText(off,{exact:false}).waitFor();
      await wait(viewer,"Here");
    }
    await button(actor,"Leave classroom").click();await wait(viewer,"Left the classroom");
    await enter(actor);await wait(viewer,"Here again");
    await actor.context().setOffline(true);
    try{await wait(actor,"Checking connection");assert.ok(!(await status(actor).innerText()).includes("Left"));}
    finally{await actor.context().setOffline(false);}
    await wait(actor,"Here");
    const n=await actor.evaluate(()=>{const count=window.__classroomConnections;window.__classroomSignal.close(4000);return count;});
    await actor.waitForFunction(count=>window.__classroomConnections>count,n,{timeout:25000});
    await button(actor,"Leave classroom").waitFor();await wait(viewer,"Here");
    const second=await actor.context().newPage();
    second.on("response",r=>{const u=new URL(r.url());if(u.pathname.endsWith("/classroom/")&&u.pathname.startsWith("/api/"))console.log("replacement admission",r.status());});
    await second.goto(actor.url());await enter(second);
    // Only the new connection publishes this track; an old "Here again" label is not proof of handoff.
    await button(second,"Microphone").click();
    await other(viewer).getByText("Microphone on",{exact:false}).waitFor();
    await wait(viewer,"Here again");
    await button(actor,"Leave classroom").waitFor({state:"hidden",timeout:20000});
    await actor.getByText(/^This account entered the classroom in another tab or window/).waitFor();
    await button(viewer,"Leave classroom").waitFor();
    await second.close();await wait(viewer,"Connection interrupted");
    await actor.reload();await enter(actor);await wait(viewer,"Here again");
    console.log(width,actor===t?"teacher":"learner","intentional leave, muted presence, reconnect, superseded session and tab closure passed");
  }
  assert.ok(await clock(t)<=initial&&await clock(l)<=initial);
  assert.equal(await serverStart(t),original);assert.equal(await serverStart(l),original);
}
