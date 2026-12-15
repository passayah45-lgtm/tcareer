// Signed-in local acceptance only; no fixture writes or personal data in the output.
import assert from "node:assert/strict";
import {mkdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const before=process.argv[2]==="before", origin=previewOrigin("http://localhost:3467");
const output=process.env.TCAREER_EVIDENCE_DIR||join("D:/T-Career-Development/classroom-qa-temp","dashboard-summaries");
await mkdir(output,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
try{
 for(const teacher of [false,true]){
  const role=teacher?"instructor":"student",root=teacher?"/instructor/language-teaching":"/language-learning";
  const p=await browser.newPage(),errors=[];p.on("pageerror",e=>errors.push(e.name));
  const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-qa-canvasowner.json"),"utf8"));
  await p.goto(origin+"/login?next="+encodeURIComponent(root+"/dashboard"));
  await p.locator("[name=email]").fill(creds.email);await p.locator("[name=password]").fill(creds.password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+root+"/dashboard");
  for(const width of before?[1280,390]:[1280,820,390]){
   await p.setViewportSize({width,height:850});
   const response=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/english/dashboard/")&&r.status()===200);
   await p.reload();const body=(await (await response).json()).data;
   const area=before?p.getByRole("heading",{name:teacher?"Homework awaiting review":"My homework",exact:true}):p.getByRole("navigation",{name:"Homework and feedback"});
   await area.waitFor();await area.evaluate(el=>window.scrollTo({top:el.getBoundingClientRect().top+scrollY-110,behavior:"instant"}));
   await p.screenshot({path:join(output,(before?"before-":"after-")+role+"-"+width+".png")});
   if(before){
    const a=await p.locator('a[href*="/materials#homework-"]').count(),b=await p.locator('a[href$="/materials#feedback"]').count();
    assert.ok(a&&b);console.log(role,width,"before:",a,"homework and",b,"feedback record links");continue;
   }
   assert.ok(!("reports" in body)&&!("homework" in body)&&!("drafts" in body));
   assert.equal(await area.getByRole("link").count(),2);
   assert.equal(await p.locator('a[href*="/materials#homework"], a[href$="/materials#feedback"]').count(),0);
   for(const view of ["homework","feedback"]){
    const card=p.locator('a[href*="progress?view='+view+'"]');
    assert.equal(await card.count(),1);
    const counts=await card.locator("dd").allTextContents(), labels=await card.locator("dt").allTextContents();
    const expected=view==="homework"?(teacher?["Drafts","With learner","Awaiting review","Reviewed"]:["New","In Progress","History"]):(teacher?["Drafts","Published"]:["New","Previous"]);
    assert.deepEqual(labels,expected);
    const q=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/english/progress/")&&new URL(r.url()).searchParams.get("view")===view);
    await card.focus();await card.press("Enter");let data=(await(await q).json()).data;
    const all=[];
    while(true){
     all.push(...data.rows);if(all.length>=data.count)break;
     assert.ok(data.rows.length);const next=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/english/progress/")&&new URL(r.url()).searchParams.get("view")===view);
     await p.getByRole("button",{name:"Next",exact:true}).click();data=(await(await next).json()).data;
    }
    assert.equal(all.length,data.count);
    if(teacher&&view==="feedback"){
     const drafts=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/english/progress/")&&new URL(r.url()).searchParams.get("feedback_state")==="draft");
     await p.getByLabel("Feedback status").selectOption("draft");await p.getByRole("button",{name:"Apply filters"}).click();
     const d=(await(await drafts).json()).data;assert.deepEqual(counts.map(Number),[d.count,all.length]);
     if(d.count)await p.getByRole("link",{name:"Continue private report draft"}).first().waitFor();
    }else if(view==="homework"){
     const groups=teacher?[["draft"],["assigned","in_progress","revision_requested"],["submitted","under_review"],["reviewed"]]:[["assigned"],["in_progress","revision_requested"],["submitted","under_review","reviewed"]];
     assert.deepEqual(counts.map(Number),groups.map(g=>all.filter(r=>g.includes(r.status)).length));
    }else{
     assert.ok(all.every(r=>typeof r.viewed==="boolean"));
     const unread=all.filter(r=>!r.viewed).length;
     assert.deepEqual(counts.map(Number),[unread,all.length-unread]);
    }
    console.log(role,width,view,JSON.stringify(Object.fromEntries(labels.map((k,i)=>[k,Number(counts[i])]))),"verified against workspace");
    await p.getByRole("link",{name:"Back to dashboard",exact:true}).click();await area.waitFor();
   }
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  assert.deepEqual(errors,[]);await p.close();
 }
}finally{await browser.close()}
