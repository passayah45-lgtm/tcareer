import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
const btn=(p,name)=>p.getByRole("button",{name,exact:true});
const notes=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
export async function verifySaveRecovery(t,l){
  // Delay the renewal, not the booking heartbeat. The real 55-second
  // document authority must expire, and then be replaced, not extended.
  await notes(t).waitFor();
  for(const p of [t,l]){
    const save=btn(p,"Save notes");
    await save.waitFor();
    assert.equal(await save.locator("span").isVisible(),false);
    assert.equal(await save.getAttribute("title"),"Save notes");
    await save.hover();
    assert.match(await save.evaluate(el=>getComputedStyle(el,"::after").content),/Save notes/);
    await save.focus();
    await p.keyboard.press("Tab");
    await p.keyboard.press("Shift+Tab");
    assert.equal(await save.evaluate(el=>el===document.activeElement),true);
    await p.mouse.move(0,0);
    assert.match(await save.evaluate(el=>getComputedStyle(el,"::after").content),/Save notes/);
  }
  const original=await t.evaluate(()=>{window.__originalDoc=window.__teachingSocket;
    window.__docClose=new Promise(r=>window.__originalDoc.addEventListener("close",e=>r(e.code),{once:true}));
    return window.__classroomConnections;});
  let resume;
  const delayed=new Promise(resolve=>{resume=resolve;});
  await t.route("**/classroom/*/document/",async r=>{await delayed;await r.continue().catch(()=>{});});
  try{
    await t.waitForFunction(()=>window.__originalDoc.readyState===3,null,{timeout:75000});
    console.log("Expired document connection code",await t.evaluate(()=>window.__docClose));
  }finally{await t.unroute("**/classroom/*/document/");resume();}
  await notes(t).fill("Recovered document");
  await btn(t,"Save notes").click();
  await notes(l).filter({hasText:"Recovered document"}).waitFor();
  assert.equal(await t.evaluate(()=>window.__classroomConnections),original);
  console.log("Document renewal recovered without media reentry");

  await t.evaluate(()=>{
    const socket=window.__teachingSocket,send=socket.send.bind(socket);
    socket.send=data=>{if(JSON.parse(data).update)window.__releaseEdit=()=>{socket.send=send;send(data);};else send(data);};
  });
  await notes(t).fill("Durable before navigation");
  await btn(t,"Save all lesson materials").click();await btn(t,"Teaching pages").click();await btn(t,"Add page").click();
  await t.getByText("Saving before switching pages...",{exact:false}).first().waitFor({timeout:3000});
  await t.waitForFunction(()=>!!window.__releaseEdit);await t.evaluate(()=>window.__releaseEdit());
  for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
  await btn(t,"Teaching pages").click();await t.getByRole("button").filter({has:t.getByText("1. Page 1",{exact:true})}).click();
  for(const p of [t,l])await notes(p).filter({hasText:"Durable before navigation"}).waitFor();
  console.log("Concurrent Save all and switch retained distinct content for both editors");
  // Lose a committed ACK on an otherwise open socket, then deliver it late.
  const ledger=()=>{
    const id=new URL(t.url()).pathname.split("/").at(-2);assert.match(id,/^[a-f0-9-]{36}$/);
    const code="from apps.profiles.classroom_models import TeachingPage;p=TeachingPage.objects.get(room__booking_id='"+id+"',room__booking__learner__email__startswith='student-qa-movesuite',number=1);print(p.revision,p.modified_at.isoformat())";
    return execFileSync("python",["tools/classroom/local.py","django","shell","-c",code],{encoding:"utf8"}).trim();
  };
  await t.evaluate(()=>{const ws=window.__teachingSocket,receive=ws.onmessage;window.__lostAck=false;
    ws.onmessage=e=>{if(JSON.parse(e.data).ack){window.__lostAck=true;window.__lateAck=()=>receive.call(ws,e);}else receive.call(ws,e);};});
  await notes(t).fill("Already committed despite missing receipt");await t.waitForFunction(()=>window.__lostAck);
  await notes(l).filter({hasText:"Already committed despite missing receipt"}).waitFor();
  const stamp=ledger();
  await t.getByText("All changes saved.",{exact:true}).waitFor({timeout:25000});await t.evaluate(()=>window.__lateAck());
  assert.equal(ledger(),stamp);assert.equal(await t.evaluate(()=>window.__classroomConnections),original);
  console.log("Lost PostgreSQL receipt: replay recovered without duplicate revision or timestamp change");
  const nav=t.getByRole("complementary",{name:"Teaching pages"}),path="**/classroom/*/pages/";
  if(!await nav.isVisible())await btn(t,"Teaching pages").click();
  for(const action of ["Keep current page","Retry switch"]){
    await t.route(path,r=>r.fulfill({status:503,body:""}),{times:1});
    await nav.getByRole("button").filter({has:t.getByText("2. Page 2",{exact:true})}).click();
    await btn(nav,action).click();
    if(action==="Keep current page"){await btn(nav,"Retry switch").waitFor({state:"hidden"});await notes(l).filter({hasText:"Already committed despite missing receipt"}).waitFor();}
    else for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
  }
  await btn(nav,"Close").click();
  console.log("Failed page selection can be kept or retried without losing the original page");
}
