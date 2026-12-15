import {randomBytes} from "node:crypto";
import {readFileSync} from "node:fs";
import {Worker} from "node:worker_threads";
import {createServer} from "node:http";
import {WebSocketServer} from "ws";

// Local pilot only. The browser never receives this machine credential.
const pilot=process.env.TCAREER_FREE_PILOT==="1";
const control=pilot?process.env.CLASSROOM_CONTROL:Object.fromEntries(readFileSync(process.env.CLASSROOM_ENV_FILE,"utf8").trim().split(/\r?\n/).map(s=>s.split("="))).CLASSROOM_CONTROL;
if(!control||control.length<40)throw Error("Local classroom configuration required");
const watchers=new WeakMap();
const origin=pilot?[...(await import("../../tools/classroom/media-origins.mjs")).mediaOrigins(process.env)][0]:"http://localhost:3457";
const server=createServer(async(q,r)=>{
  if(q.method==="GET"&&q.url==="/ready")return r.writeHead(204).end();
  if(q.method!=="POST"||q.url!=="/workspace-changed"||q.headers["x-classroom-control"]!==control)return r.writeHead(404).end();
  try{let body="";for await(const part of q){body+=part;if(body.length>256)return r.writeHead(413).end();}
    const {room,version}=JSON.parse(body);
    if(typeof room!=="string"||!Number.isSafeInteger(version))return r.writeHead(400).end();
    for(const client of wss.clients)if(client.readyState===1&&watchers.get(client)===room)client.send(JSON.stringify({workspace_changed:version}));
    r.writeHead(204).end();
  }catch{r.writeHead(400).end();}
});
const wss=new WebSocketServer({noServer:true,maxPayload:90000,perMessageDeflate:false});
server.on("upgrade",(req,socket,head)=>{
  if(req.headers.origin!==origin||req.url!=="/teaching-sync"||wss.clients.size>=16)return socket.destroy();
  wss.handleUpgrade(req,socket,head,ws=>wss.emit("connection",ws));
});
function merge(snapshot,update){
  return new Promise((resolve,reject)=>{
    const worker=new Worker(new URL("./validate-update.mjs",import.meta.url),{resourceLimits:{maxOldGenerationSizeMb:64}});
    const done=(value)=>{clearTimeout(timer);void worker.terminate();if(value)resolve({...value,snapshot:Buffer.from(value.snapshot).toString("base64")});else reject(422);};
    const unavailable=()=>{clearTimeout(timer);void worker.terminate();reject(503);};
    const timer=setTimeout(unavailable,3500);
    worker.once("error",unavailable);worker.once("message",done);
    worker.postMessage({snapshot:Buffer.from(snapshot,"base64"),update:Buffer.from(update,"base64")});
  });
}
wss.on("connection",ws=>{
  const challenge=randomBytes(24).toString("hex");let grant="",bound=null,rev=-1,busy=false,lastWrite=0,rate=0;
  let policyVersion=0;
  const send=m=>{if(ws.readyState===1)ws.send(JSON.stringify(m));};
  const store=async(data)=>{
    const r=await fetch("http://127.0.0.1:"+(pilot?8000:8157)+"/api/v1/english/classroom/document-store/",{method:"POST",
      headers:{"Content-Type":"application/json","X-Classroom-Control":control,Host:"localhost"},
      body:JSON.stringify({...data,grant,challenge,bound,bind:true,save_time:true,policy:true,watch:true}),signal:AbortSignal.timeout(4500)});
    if(!r.ok)throw r.status;
    const result=await r.json();
    if(!result.bound||(bound&&result.bound!==bound))throw 403;
    bound=result.bound;
    watchers.set(ws,result.watch_room);
    if(result.permissions&&policyVersion!==result.permissions.version){policyVersion=result.permissions.version;send({permissions:result.permissions});}
    return result;
  };
  const fail=e=>ws.close(e===401?4001:e===403||e===404?4403:e===422||e===413?4422:1013);
  const poll=async()=>{if(!grant||busy)return;busy=true;
    try{const data=await store({op:"read",since:rev});if("snapshot" in data){rev=data.revision;send({snapshot:data.snapshot,saved_at:data.saved_at});}}
    catch(e){fail(e);}finally{busy=false;}};
  const timer=setInterval(()=>{rate=0;void poll();},900),deadline=setTimeout(()=>{if(!grant)ws.close(4001);},10000);
  ws.on("close",()=>{clearInterval(timer);clearTimeout(deadline);});ws.on("error",()=>ws.terminate());
  ws.on("message",async(raw,binary)=>{
    try{
      if(binary||++rate>12)throw 422;
      const m=JSON.parse(raw);
      if(typeof m.grant==="string"&&m.grant.length<1024){grant=m.grant;await poll();return;}
      if(grant&&m.check===true&&Number.isSafeInteger(m.seq)){
        if(busy){send({retry:m.seq});return;}
        busy=true;
        try{const stored=await store({op:"read"});rev=stored.revision;
          send({snapshot:stored.snapshot,saved_at:stored.saved_at,ack:m.seq});}
        finally{busy=false;}return;
      }
      if(!grant||typeof m.update!=="string"||!m.update.length||m.update.length>87400||!Number.isSafeInteger(m.seq))throw 422;
      if(busy||Date.now()-lastWrite<220){send({retry:m.seq});return;}
      busy=true;lastWrite=Date.now();
      try{
        const base=await store({op:"read"});const {snapshot,touched,content}=await merge(base.snapshot,m.update);
        if(touched.some(k=>!base.permissions?.[k]))throw 423;
        // A changed base is retried, never replaced by a stale snapshot.
        const saved=await store({op:"save",base:base.revision,snapshot,touched,content,permission_version:base.permissions.version,source_version:m.version??1});
        rev=saved.revision;send({snapshot,saved_at:saved.saved_at,ack:m.seq});
      }catch(e){if(e===409)send({retry:m.seq});else if(e===423){
        const stored=await store({op:"read"});rev=stored.revision;
        send({restricted:m.seq,snapshot:stored.snapshot,saved_at:stored.saved_at,permissions:stored.permissions});
      }else throw e;}finally{busy=false;}
    }catch(e){fail(e);}
  });
  send({challenge});
});
// A forked QA worker can restart on its own loopback port without interrupting another lesson.
server.listen(process.send?Number(process.env.QA_DOCUMENT_PORT??3459):3459,pilot?"0.0.0.0":"127.0.0.1",()=>{
  process.send?.({port:server.address().port});
});
if(process.send)process.once("disconnect",()=>process.exit());
