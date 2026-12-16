// Loopback pilot only. The SFU lives in this PID namespace; if the guard exits,
// Docker terminates the SFU as well. Port 7880 never leaves the container.
import http from "node:http";
import {presentations} from "./presenter.mjs";
import {mediaOrigins} from "./media-origins.mjs";
import {createHmac} from "node:crypto";
import {spawn} from "node:child_process";
import {writeFileSync} from "node:fs";
import {isIPv4} from "node:net";
const {CLASSROOM_SECRET:key,CLASSROOM_CONTROL:control}=process.env;
if(!/^[a-f0-9]{64}$/.test(key||"")||!/^[a-f0-9]{64}$/.test(control||"")) throw Error("Missing private local configuration");
const pilot=process.env.TCAREER_FREE_PILOT==="1";
const issuer=pilot?"tcareer-pilot":"tcareer-local";
const origin=pilot?process.env.PILOT_ORIGIN:"http://localhost:3457", admin="http://127.0.0.1:7880";
const browserOrigins=mediaOrigins(process.env);
if(pilot&&(!isIPv4(process.env.CLASSROOM_MEDIA_IP)||key===control))throw Error("Missing pilot media configuration");
// Only the opt-in sidecars share the existing API container's network namespace.
const api=(pilot?"http://127.0.0.1:8000":"http://host.docker.internal:8157")+"/api/v1/english/classroom/media-gate/";
const config=pilot?"/run/tcareer/media.yaml":"/tmp/media.yaml";
writeFileSync(config, JSON.stringify({port:7880,bind_addresses:["127.0.0.1"],
  keys:{[issuer]:key},rtc:{node_ip:process.env.CLASSROOM_MEDIA_IP,use_external_ip:false,
    enable_loopback_candidate:false,...(pilot?{}:{interfaces:{includes:["eth0"]}}),udp_port:7882,tcp_port:7881,stun_servers:[]},
  room:{auto_create:true,max_participants:2},logging:{level:"error"}}),{mode:0o600});
const media=spawn("livekit-server",["--config",config],{stdio:["ignore","ignore","inherit"]});
media.on("exit",()=>process.exit(1));
const failClosed=(code)=>{console.error("Stopping local media:",code);media.kill("SIGKILL");process.exit(1);};
const b64=x=>Buffer.from(JSON.stringify(x)).toString("base64url");
function adminToken(video){
  const data=b64({alg:"HS256",typ:"JWT"})+"."+b64({iss:issuer,exp:Math.floor(Date.now()/1000)+15,video});
  return data+"."+createHmac("sha256",key).update(data).digest("base64url");
}
async function rpc(method,body,video){
  const r=await fetch(admin+"/twirp/livekit.RoomService/"+method,{method:"POST",headers:{
    Authorization:"Bearer "+adminToken(video),"Content-Type":"application/json"},
    body:JSON.stringify(body),signal:AbortSignal.timeout(2500)});
  if(!r.ok)throw Error("media-control-"+method+"-"+r.status);
  return r.json();
}
async function gate(body){
  const r=await fetch(api,{method:"POST",headers:{"Content-Type":"application/json","X-Classroom-Control":control},
    body:JSON.stringify(body),signal:AbortSignal.timeout(2500)});
  if(!r.ok)throw Error("authority-"+r.status);
  return r.json();
}
let healthy=false,lastSweep=0;
const presenters=presentations(rpc), signaling=new Map();
async function sweep(){
  const members=[],active=[],sharing=[];
  for(const r of (await rpc("ListRooms",{},{roomList:true})).rooms||[]){
    for(const p of (await rpc("ListParticipants",{room:r.name},{roomAdmin:true,room:r.name})).participants||[]){
      members.push([r.name,p.identity]);
      if(p.state==="ACTIVE"||p.state===2)active.push([r.name,p.identity]);
      if(p.tracks?.some(t=>!t.muted&&(t.source==="SCREEN_SHARE"||t.source===3)))sharing.push([r.name,p.identity]);
    }
  }
  const result=await gate({op:"observe",members,active,sharing});
  for(const [room,identity] of result.remove){
    try{await rpc("RemoveParticipant",{room,identity},{roomAdmin:true,room});}
    catch(err){if(err.message!=="media-control-RemoveParticipant-404")throw err;}
  }
  await presenters.reconcile();
  healthy=true;lastSweep=Date.now();
}
async function monitor(){
  try{await sweep();}catch(err){
    // No traffic can enter during cold start. Once admitted, never extend a failed lease.
    if(healthy||process.uptime()>20)failClosed(/^(media-control-|authority-)/.test(err.message)?err.message:err.cause?.code||err.name);
  }
  setTimeout(monitor,1500);
}
setTimeout(monitor,2500);
setInterval(()=>{if(healthy&&Date.now()-lastSweep>10000)failClosed("watchdog");},1000);

const server=http.createServer(async(req,res)=>{
  if(req.url==="/presentation"&&req.method==="POST"&&healthy&&req.headers["x-classroom-control"]===control){
    try{
      let raw="";for await(const chunk of req){raw+=chunk;if(raw.length>200)throw Error();}
      const {action,room,identity}=JSON.parse(raw);
      if(!["start","stop"].includes(action)||![room,identity].every(v=>typeof v==="string"&&/^[0-9a-f-]{36}$/.test(v)))throw Error();
      if(action==="start"&&!signaling.has(identity))throw Error();
      res.writeHead(await presenters.change(room,identity,action));
    }catch{res.writeHead(503);}
    res.end();return;
  }
  res.writeHead(req.url==="/ready"&&req.method==="GET"?
  (healthy&&Date.now()-lastSweep<10000?204:503):403,{"Cache-Control":"no-store"});res.end();});
server.on("upgrade",async(req,socket,head)=>{
  socket.on("error",()=>socket.destroy());
  try{
    const url=new URL(req.url,origin), grant=url.searchParams.get("access_token");
    if(!healthy||!browserOrigins.has(req.headers.origin)||!["/rtc","/rtc/v1"].includes(url.pathname)||
       req.method!=="GET"||url.origin!==origin||url.searchParams.getAll("access_token").length!==1||
       !grant||grant.length>8192)throw Error();
    const proof=/(?:^|;\s*)tc_classroom=([\w-]+)(?:;|$)/.exec(req.headers.cookie||"")?.[1];
    if(!proof)throw Error();
    const admit=()=>gate({op:"admit",grant,proof});
    const decision=await admit();if(!decision.ok)throw Error();
    if(decision.handoff){
      // Let the regular guard evict the old lease before the SFU enforces its two-seat limit.
      const {room,identity}=decision.handoff,deadline=Date.now()+6000;
      for(;;){
        let members;
        try{members=(await rpc("ListParticipants",{room},{roomAdmin:true,room})).participants||[];}
        catch(err){if(err.message!=="media-control-ListParticipants-404")throw err;members=[];}
        if(members.length<2||members.some(p=>p.identity===identity))break;
        if(socket.destroyed||Date.now()>=deadline)throw Error();
        await new Promise(resolve=>setTimeout(resolve,300));
      }
      if(socket.destroyed||!(await admit()).ok)throw Error();
    }
    // Even a valid SFU-issued reconnect token must re-enter on baseline sources.
    const claims=JSON.parse(Buffer.from(grant.split(".")[1],"base64url"));
    const identity=claims.sub,room=claims.video.room;
    await presenters.change(room,identity,"stop");
    claims.video={room,roomJoin:true,canSubscribe:true,canPublish:true,canPublishData:false,canPublishSources:["camera","microphone"]};
    const data=b64({alg:"HS256",typ:"JWT"})+"."+b64(claims);
    url.searchParams.set("access_token",data+"."+createHmac("sha256",key).update(data).digest("base64url"));
    const upstream=http.request(admin+url.pathname+url.search,{headers:{Connection:"Upgrade",Upgrade:"websocket",
      "Sec-WebSocket-Key":req.headers["sec-websocket-key"],"Sec-WebSocket-Version":"13"}});
    upstream.on("upgrade",(reply,peer,initial)=>{
      signaling.set(identity,socket);
      socket.once("close",()=>{if(signaling.get(identity)===socket){signaling.delete(identity);
        void presenters.change(room,identity,"stop").catch(()=>failClosed("presentation-release"));}});
      socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "+reply.headers["sec-websocket-accept"]+"\r\n\r\n");
      if(initial.length)socket.write(initial);if(head.length)peer.write(head);
      peer.on("error",()=>socket.destroy());socket.on("close",()=>peer.destroy());peer.on("close",()=>socket.destroy());
      socket.pipe(peer).pipe(socket);
    });
    upstream.on("response",r=>{r.resume();socket.destroy();});
    upstream.on("error",()=>socket.destroy());upstream.end();
  }catch{socket.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");}
});
server.listen(7890,"0.0.0.0");
