import {chromium} from "playwright";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";
const before=process.argv[2]==="before", tag=before?"g3":"g4";
assert(["before","after"].includes(process.argv[2]));
const errors=[];
const origin="http://127.0.0.1:"+(before?3578:3580);
const folder="D:/T-Career-Development/g4-center-1213/screens";
assert(process.env.TCAREER_EVIDENCE_DIR);
await mkdir(folder,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
const dashboard="/platform/dashboard",staff="/platform/staff";
async function login(who,path=dashboard){
 const page=await browser.newPage({viewport:{width:1280,height:920}});
 page.setDefaultTimeout(14000);
 page.on("pageerror",e=>{errors.push(e.name);console.log("Script error",e.name)});
 page.on("response",r=>{if(r.status()>=500)console.log("Service error",r.status(),new URL(r.url()).pathname)});
 const password=await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",before?"g3_staff_1213":"g4_center_1213",who+".txt"),"ascii");
 await page.goto(origin+"/login?next="+encodeURIComponent(path));
 await page.locator("input[type=email]").fill(who+"@"+tag+".example.test");
 await page.locator("input[name=password]").fill(password.trim());
 await page.getByRole("button",{name:"Sign in",exact:true}).click();
 await page.waitForURL(url=>url.pathname!=="/login");
 return page;
}
async function capture(p,name){
 await p.waitForLoadState("networkidle");
 for(const width of [1280,820,390]){
  await p.setViewportSize({width,height:920});
  for(const theme of ["light","dark"]){
   await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   await p.evaluate(()=>document.fonts.ready);
   await p.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished)));
   const over=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
   console.log(name,width,theme,"overflow",over);
   await p.screenshot({path:join(folder,[tag,name,width,theme].join("-")+".png"),fullPage:true});
   if(!before)assert(over<=1);
   if(!before)assert.deepEqual(await p.locator('main input:not([type=hidden]),main textarea,main select').evaluateAll(fields=>fields.filter(f=>!f.labels?.length&&!f.hasAttribute('aria-label')&&!f.hasAttribute('aria-labelledby')).map(f=>f.name)),[]);
  }
 }
 await p.setViewportSize({width:1280,height:920});
}
try {
 const root=await login("requester");
 if(before){
   await root.getByRole("heading",{name:/control center/i}).waitFor();
   await capture(root,"overview");
   for(const name of ["audit","staff","operations"]){
     await root.goto(origin+"/platform/"+name);
     await capture(root,name);
   }
 }else{
  const visit=async(p,path,text)=>{
   await p.goto(origin+path);
   await p.getByText(text).first().waitFor();
   await p.waitForLoadState("networkidle");
   assert.equal(await p.locator("main [role=alert]").count(),0,path);
  };
  const button=(p,name)=>p.getByRole("button",{name,exact:true});
  const side=p=>p.getByRole("navigation",{name:"Control Center",exact:true});
  await root.getByText("Active learners",{exact:true}).waitFor();
  await root.getByRole("link",{name:/Internal staff People with current assignments/}).waitFor();
  assert.equal(await side(root).getByText("Verification",{exact:true}).count(),0);
  await capture(root,"overview");
  await root.route("**/management/dashboard/?view=overview&days=90",r=>r.abort(),{times:1});
  await button(root,"90 days").click();
  await root.locator("main [role=alert]").waitFor();
  await button(root,"Retry").click();
  await root.getByRole("heading",{name:"Last 90 days"}).waitFor();
  await button(root,"7 days").click();
  await root.getByRole("heading",{name:"Last 7 days"}).waitFor();
  await root.setViewportSize({width:390,height:920});
  const trigger=button(root,"Control Center navigation");
  await trigger.focus();await root.keyboard.press("Enter");
  assert(await side(root).isVisible());
  await root.keyboard.press("Escape");
  assert(await trigger.evaluate(e=>document.activeElement===e));
  assert(!await side(root).isVisible());
  await root.setViewportSize({width:1280,height:920});
  await root.getByRole("searchbox",{name:/Search accounts/}).fill("Nina");
  await button(root,"Run search").click();
  await root.getByText("Nina Park",{exact:false}).first().waitFor();
  await capture(root,"records");
  await root.locator('main input[name=q]').fill("absent-test-name");
  await root.getByRole("main").getByRole("button",{name:"Search",exact:true}).click();
  await root.getByText(/No matches/).waitFor();
  for(const [name,marker] of [["security","Account protection"],["health","Database query"],["configuration","Control boundaries"],["services","Service oversight"]]){
    await visit(root,dashboard+"?view="+name,marker);await capture(root,name);
  }
  await visit(root,"/platform/operations","Operations queues");
  assert.equal(await root.locator('a[href="/platform/verification"]').count(),0);
  await capture(root,"operations");
  await button(root,"Deactivate").first().click();
  const dialog=root.getByRole("dialog",{name:"Confirm operation"});
  await dialog.waitFor();
  assert(await button(root,"Confirm action").isDisabled());
  await root.keyboard.press("Escape");
  await dialog.waitFor({state:"hidden"});
  await visit(root,"/platform/audit","Audit center");
  await root.locator("main details").nth(1).locator("summary").click();
  await root.getByText("Previous state",{exact:true}).first().waitFor();
  await capture(root,"audit");
  await root.locator("main input[name=q]").fill("staff.");
  await button(root,"Search audit").click();
  await root.waitForLoadState("networkidle");
  await visit(root,staff,"Staff members");await capture(root,"staff");
  const desk=section=>staff+"?section="+section;
  await visit(root,desk("catalog"),"Roles and permissions");
  assert.equal(await root.locator("main li").count(),35);
  assert.equal(await root.locator("main li").filter({hasText:/reserved/i}).count(),29);
  await visit(root,desk("departments"),/Jordan Bell/);
  assert.equal(await root.getByText(/pending appointments$/).count(),11);
  await capture(root,"departments");
  await visit(root,desk("appointments"),"Nina Park");
  await capture(root,"appointments");
  await root.locator("main article").filter({hasText:"Nina Park"}).getByText("Inspect access").click();
  await button(root,"Check account permissions").first().click();
  await root.getByText(/Account prerequisites/).waitFor();
  await visit(root,desk("requests"),/Sam Lee/);
  assert.equal(await button(root,"Approve").count(),0);
  assert.equal(await button(root,"Withdraw request").count(),4);
  await capture(root,"requests");
  await button(root,"Your decisions").click();
  await root.getByText("No matching requests.").waitFor();
  const approver=await login("approver",desk("requests"));
  await button(approver,"Your decisions").click();
  await approver.getByText(/Sam Lee/).first().waitFor();
  await approver.waitForLoadState("networkidle");
  assert.equal(await approver.getByText("Awaiting your decision",{exact:true}).count(),4);
  await approver.locator("main input[name=q]").fill("Sam Lee");
  const filtered=approver.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/management/requests/")&&new URL(r.url()).searchParams.get("q")==="Sam Lee");
  await button(approver,"Apply filters").click();
  assert.equal((await filtered).status(),200);
  await approver.locator("main article").filter({hasText:"Sam Lee"}).waitFor();
  assert.equal(await approver.locator("main article").count(),1);
  await button(approver,"Approve").click();
  await capture(approver,"decision");
  await button(approver,"Confirm: Approve").click();
  assert(await approver.locator('textarea[name=reason]').evaluate(e=>!e.validity.valid&&document.activeElement===e));
  await button(approver,"Cancel").click();
  const lead=await login("director",staff);
  await lead.getByText("Staff members").waitFor();
  assert.equal(await side(lead).getByText(/Audit center|Identity checks|Configuration|Executive overview/).count(),0);
  await visit(lead,desk("directory"),"Nina Park");
  assert.equal(await lead.getByText("Ari West").count(),0);
  await capture(lead,"directory");
  await lead.locator("main article").filter({hasText:"Nina Park"}).getByRole("link",{name:/Staff profile/}).click();
  await lead.getByText(/Reports to Jordan Bell/).waitFor();
  assert.equal(await lead.getByText(/Check account permissions/).count(),0);
  await capture(lead,"profile");
  await visit(lead,desk("requests"),/Sam Lee/);
  assert.equal(await lead.getByText(/Ari West/).count(),0);
  assert.equal(await button(lead,"Approve").count(),0);
  await lead.goto(origin+dashboard);
  await lead.getByRole("heading",{name:"Workspace access"}).waitFor();
  const editor=await login("editor",staff);
  await editor.waitForURL(origin+"/language-learning/academic");
  await editor.goto(origin+staff);
  await editor.getByRole("heading",{name:"Workspace access"}).waitFor();
  assert.equal(await editor.locator("#center-menu").count(),0);
  await capture(editor,"denied");
  assert.deepEqual(errors,[]);
  console.log("Control Center role, workflow and responsive checks passed.");
 }
} finally {await browser.close()}
