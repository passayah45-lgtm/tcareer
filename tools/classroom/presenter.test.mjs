import assert from "node:assert/strict";
import test from "node:test";
import {presentations} from "./presenter.mjs";
test("one presenter; no handoff while previous screen is still present",async()=>{
  const permissions=[];let tracks=[];
  const service=presentations(async(method,body)=>{
    if(method==="UpdateParticipant")permissions.push(body.permission.canPublishSources);
    return {tracks};
  });
  assert.deepEqual(await Promise.all(["teacher","learner"].map(id=>service.change("room",id,"start"))),[204,409]);
  tracks=[{source:"SCREEN_SHARE"}];await service.reconcile();
  await service.change("room","learner","stop");assert.equal(permissions.length,1);
  await service.change("room","teacher","stop");assert.equal(await service.change("room","learner","start"),409);
  tracks=[];await service.reconcile();assert.equal(await service.change("room","learner","start"),204);
  assert.deepEqual(permissions,[["CAMERA","MICROPHONE","SCREEN_SHARE"],["CAMERA","MICROPHONE"],["CAMERA","MICROPHONE"],["CAMERA","MICROPHONE","SCREEN_SHARE"]]);
});
test("uncertain permission change keeps the seat until revocation succeeds",async()=>{
  let fail=true;
  const service=presentations(async()=>{if(fail)throw Error("offline");return {};});
  await assert.rejects(service.change("room","teacher","start"));
  assert.equal(await service.change("room","learner","start"),409);
  fail=false;await service.reconcile();assert.equal(await service.change("room","learner","start"),204);
});
