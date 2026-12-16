import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";
import {presentUntilClosure} from "./verify-screen-share.mjs";
const btn=(p,name)=>p.getByRole("button",{name,exact:true});
export async function verifyDelivery(t,l,width){
  const failures=[];
  for(const [p,q,who,role] of [[t,l,"Teacher Demo","teacher"],[l,t,"Learner Demo","learner"]]){
    const url="**/renew/";
    let resume;const gate=new Promise(r=>resume=r);
    await q.route(url,async route=>{await gate;await route.continue();});
    const sent=p.waitForResponse(r=>r.url().endsWith("/interactions/")&&r.request().method()==="POST"&&r.request().postDataJSON()?.action==="question");
    await btn(p,"Interactions").click();await btn(p,"Question").click();
    const response=await sent;assert.equal(response.status(),200);
    const rec=q.waitForResponse(r=>r.url().endsWith("/renew/")&&r.ok());
    await new Promise(r=>setTimeout(r,8500));resume();
    const remote=(await (await rec).json()).data.interactions;
    await q.unroute(url);
    console.log(who,"commit",response.status(),"remote revision",remote[role].reaction_version,
      "legacy value present",!!remote[role].reaction,"pending recipient signals",remote.inbox?.length??0);
    try{await q.getByText(who+": Question",{exact:true}).waitFor({timeout:4500});}
    catch{failures.push(who);}
  }
  assert.deepEqual(failures,[],"A completed server reaction must be rendered on the other participant's screen");
  const dir=join(process.env.TCAREER_EVIDENCE_DIR||"D:/T-Career-Development/evidence","classroom-7e1");await mkdir(dir,{recursive:true});
  for(const sharing of [false,true]){
    if(sharing){
      await presentUntilClosure(t,l);
      for(const [p,q] of [[t,l],[l,t]]){
        await btn(p,"Interactions").click();await btn(p,"Raise hand").click();
        await q.locator("figure").getByText("Hand raised",{exact:true}).waitFor();
        if(p===l)await btn(t,"Acknowledge hand").click();
        else{await btn(p,"Interactions").click();await btn(p,"Lower hand").click();}
        await q.locator("figure").getByText("Hand raised",{exact:true}).waitFor({state:"hidden"});
      }
    }
    for(const [p,q,name,role] of [[t,l,"Teacher Demo","learner"],[l,t,"Learner Demo","teacher"]]){
    for(const label of ["Understood","Confused","Question","Finished","Appreciation","Repeat please"]){
      await btn(p,"Interactions").click();await btn(p,label).click();
      const text=q.getByText(name+": "+label,{exact:true});
      await text.waitFor();
      if(!sharing&&label==="Understood"&&width===1280)await q.screenshot({path:join(dir,"reaction-received-"+role+".png")});
      await text.waitFor({state:"hidden",timeout:7000});
    }
  }
  }
  await btn(t,"Stop sharing").click();
  console.log(width,"all six reactions rendered and expired for both recipients, delayed renewal recovered");
}
