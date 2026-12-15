// No participant credentials. Exercise the running guard in addition to testing its exact allowlist.
import assert from "node:assert/strict";
import {once} from "node:events";
import WebSocket from "ws";

const ready=await fetch("http://127.0.0.1:7890/ready",{signal:AbortSignal.timeout(5000)});
assert.equal(ready.status,204);
for(const origin of ["http://localhost:3483","http://localhost:3481"]){
  const ws=new WebSocket("ws://127.0.0.1:7890/rtc",{origin,handshakeTimeout:5000});
  ws.once("open",()=>{ws.terminate();assert.fail("An anonymous connection was admitted")});
  const [,response]=await once(ws,"unexpected-response",{signal:AbortSignal.timeout(6000)});
  assert.equal(response.statusCode,403);
  response.resume();
}
console.log("Running guard is healthy. Unapproved origin rejected; approved origin alone grants no admission.");
