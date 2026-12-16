import {fork} from "node:child_process";
import {once} from "node:events";
import {join} from "node:path";
import assert from "node:assert/strict";

export async function verifySyncRestart(t,l){
  let child,port=0;
  async function start(){
    child=fork(new URL("../classroom/sync.mjs",import.meta.url),[],{stdio:["ignore","ignore","inherit","ipc"],
      env:{...process.env,QA_DOCUMENT_PORT:String(port),CLASSROOM_ENV_FILE:join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","media.env")}});
    const [address]=await once(child,"message",{signal:AbortSignal.timeout(10000)});port=address.port;
  }
  async function stop(){if(child&&child.exitCode===null){const stopped=once(child,"exit");child.kill();await stopped;}child=null;}
  const pages=[t,l],notes=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
  const cdp=await t.context().newCDPSession(t);
  try{
    await start();
    for(const p of pages)await p.evaluate(port=>{
      const Parent=window.WebSocket;window.WebSocket=class extends Parent{
        constructor(url,...rest){super(new URL(url,location.href).pathname==="/teaching-sync"?"ws://127.0.0.1:"+port+"/teaching-sync":url,...rest);}
      };window.__teachingSocket.close(4001);
    },port);
    for(const p of pages)await p.waitForFunction(port=>window.__teachingSocket.url.includes(":"+port+"/")&&window.__teachingSocket.readyState===1,port);
    const clocks=await Promise.all(pages.map(async p=>{const r=await p.waitForResponse(r=>r.ok()&&r.url().endsWith("/renew/"));return (await r.json()).data.qa_started_at;}));
    await stop();for(const p of pages)await p.waitForFunction(()=>window.__teachingSocket.readyState!==1);
    await notes(l).fill("Retained through sync service restart");
    await cdp.send("Network.enable");await cdp.send("Network.emulateNetworkConditions",{offline:false,latency:350,downloadThroughput:64000,uploadThroughput:32000});
    await start();await l.getByRole("button",{name:"Save notes",exact:true}).click();
    await notes(t).filter({hasText:"Retained through sync service restart"}).waitFor();
    for(const [i,p] of pages.entries()){
      await p.getByText("All changes saved.",{exact:true}).waitFor();
      const r=await p.waitForResponse(r=>r.ok()&&r.url().endsWith("/renew/"));assert.ok(clocks[i]);assert.equal((await r.json()).data.qa_started_at,clocks[i]);
    }
    console.log("Restarted isolated sync process: pending text recovered with 350ms latency and capped bandwidth; original clock on both sides");
  }finally{await cdp.detach();await stop();}
}
