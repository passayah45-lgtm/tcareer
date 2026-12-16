// Local review only: no login, room entry, document grant or service restarts.
import assert from "node:assert/strict";
import WebSocket from "ws";

const origin="http://localhost:3457";
async function check(label,fn){
  try{await fn();console.log(label+": ready");}
  catch{console.error(label+": unavailable or unexpected response");process.exitCode=1;}
}
async function probe(url,status,type){
  const r=await fetch(url,{redirect:"manual",signal:AbortSignal.timeout(10000)});
  try{
    assert.equal(r.status,status);
    if(type)assert.ok(r.headers.get("content-type")?.includes(type));
  }finally{await r.body?.cancel();}
}
await check("Local sign-in page",()=>probe(origin+"/login",200,"text/html"));
await check("Protected lesson API via frontend",()=>probe(origin+"/api/v1/english/lessons/",401,"json"));
await check("LiveKit and Django media guard",()=>probe("http://localhost:7890/ready",204));
await check("Document service via frontend",()=>new Promise((resolve,reject)=>{
  const ws=new WebSocket("ws://localhost:3457/teaching-sync",{origin});
  const timer=setTimeout(()=>{reject();ws.terminate();},7000);
  ws.once("error",reject);
  ws.once("close",()=>{clearTimeout(timer);reject();});
  ws.once("message",data=>{
    try{assert.equal(typeof JSON.parse(data).challenge,"string");resolve();}
    catch(e){reject(e);}
    finally{clearTimeout(timer);ws.close();}
  });
}));
