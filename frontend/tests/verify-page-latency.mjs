import assert from "node:assert/strict";
import {draw} from "./verify-pages.mjs";
const btn=(p,n)=>p.getByRole("button",{name:n,exact:true});
const drawer=p=>p.getByRole("complementary",{name:"Teaching pages"});
export async function measureSwitches(t,l){
  const times=[];
  async function open(){if(!await drawer(t).isVisible())await btn(t,"Teaching pages").click();}
  async function measure(action,n){
    const label="Page "+n,expectNote=action==="select"?"Lesson page "+n:null;
    await open();const button=action==="add"?btn(t,"Add page"):drawer(t).getByRole("button").filter({has:t.getByText(n+". "+label,{exact:true})});
    const requests=[];const at=()=>Date.now()-start;let start;
    function track(role,r){if(r.ok()&&/\/(pages|document)\/$/.test(new URL(r.url()).pathname)){
      const q=r.request(),ms=Math.round(q.timing().responseStart-q.timing().requestStart);
      requests.push([role,q.method()==="GET"?"metadata":q.postDataJSON()?.action??"grant",at(),ms]);}}
    const tr=r=>track("T",r),lr=r=>track("L",r);t.on("response",tr);l.on("response",lr);
    await button.evaluate(b=>b.addEventListener("click",()=>{
      window.__switchFeedback=null;const s=performance.now(),mo=new MutationObserver(()=>{
        if(b.disabled||!b.isConnected){requestAnimationFrame(()=>{window.__switchFeedback=Math.round(performance.now()-s);});mo.disconnect();}
      });mo.observe(document.body,{attributes:true,childList:true,subtree:true});
    },{once:true}));
    start=Date.now();await button.click();const seen=await Promise.all([t,l].map(async p=>{
      await p.getByRole("heading",{name:label,exact:true}).waitFor();const heading=at();
      const editor=p.getByRole("textbox",{name:"Shared lesson notes"});await (expectNote?editor.filter({hasText:expectNote}):editor).waitFor();
      await p.locator("canvas.interactive").waitFor();return [heading,at()];
    }));const feedback=await t.evaluate(()=>window.__switchFeedback);
    t.off("response",tr);l.off("response",lr);
    console.log("SWITCH ms",action,n,JSON.stringify({feedback,teacher:seen[0],learner:seen[1],requests}));
    times.push(Math.max(seen[0][1],seen[1][1]));if(await drawer(t).isVisible())await btn(drawer(t),"Close").click();
  }
  for(const n of [1,2,3]){
    if(n>1)await measure("add",n);
    await draw(t,n===2?"Draw":"Rectangle",n*10);
    await l.getByRole("textbox",{name:"Shared lesson notes"}).fill("Lesson page "+n);
    await t.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:"Lesson page "+n}).waitFor();
    await btn(t,"Save all lesson materials").click();await t.getByText("All changes saved.",{exact:true}).waitFor();
  }
  for(const n of [1,2,3,1])await measure("select",n);
  assert.equal(times.length,6);
}
