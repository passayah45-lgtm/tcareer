import {request} from "node:http";
import {localOrigin} from "../../frontend/tests/local-origin.mjs";
const workspace=process.argv[2]==="--workspace-review";
const port=workspace?Number(process.env.TCAREER_REVIEW_PORT||3467):3457;
if(!Number.isInteger(port)||port<1024||port>65535)throw new Error("Invalid local preview port");
const uiPort=workspace?Number(process.env.TCAREER_REVIEW_UI_PORT||3468):3458;
const apiPort=workspace?Number(process.env.TCAREER_REVIEW_API_PORT||8157):8157;
if(![uiPort,apiPort].every(p=>Number.isInteger(p)&&p>=1024&&p<=65535))throw new Error("Invalid local service port");
const {server}=await localOrigin("http://127.0.0.1:"+uiPort,"http://127.0.0.1:"+apiPort,false,port);
server.on("upgrade",(req,socket,head)=>{
  const notebook=req.url==="/teaching-sync";
  if(req.headers.origin!=="http://localhost:"+port||(!notebook&&req.url.split("?")[0]!=="/_next/hmr"))return socket.destroy();
  const headers={...req.headers};
  if(notebook){delete headers.cookie;delete headers.authorization;
    // Only the validated loopback review origin maps to the local sync service's canonical origin.
    headers.origin="http://localhost:3457";}
  const upstream=request({hostname:"127.0.0.1",port:notebook?3459:uiPort,path:req.url,headers});
  upstream.on("upgrade",(res,peer,rest)=>{
    socket.write("HTTP/1.1 101 Switching Protocols\r\n"+res.rawHeaders.reduce((s,v,i)=>s+v+(i%2?"\r\n":": "),"")+"\r\n");
    if(head.length)peer.write(head);if(rest.length)socket.write(rest);
    peer.on("error",()=>socket.destroy());socket.on("error",()=>peer.destroy());
    socket.on("close",()=>peer.destroy());peer.on("close",()=>socket.destroy());socket.pipe(peer).pipe(socket);
  });
  upstream.on("error",()=>socket.destroy());upstream.end();
});
