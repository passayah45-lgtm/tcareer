import {chromium} from "playwright";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";
const before=process.argv[2]==="before", tag=before?"g4":"g5";
assert(["before","after"].includes(process.argv[2]));
const errors=[];
const origin="http://127.0.0.1:"+(before?3580:3582);
const folder="D:/T-Career-Development/g5-departments-1213/screens";
assert(process.env.TCAREER_EVIDENCE_DIR);
await mkdir(folder,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
const dept="/departments";
const dashboard="/platform/dashboard",staff="/platform/staff";
async function login(who,path=dashboard){
 const page=await browser.newPage({viewport:{width:1280,height:920}});
 page.setDefaultTimeout(14000);
 page.on("pageerror",e=>{errors.push(e.name);console.log("Script error",e.name)});
 page.on("response",r=>{if(r.status()>=500)console.log("Service error",r.status(),new URL(r.url()).pathname)});
 const password=await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",before?"g4_center_1213":"g5_departments_1213",who+".txt"),"ascii");
 await page.goto(origin+"/login"+(path?"?next="+encodeURIComponent(path):""));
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
 if(before){
   const lead=await login("director",staff);
   await lead.getByText("Staff members").waitFor();
   await capture(lead,"staff");
   await lead.goto(origin+staff+"?section=departments");
   await lead.getByText(/Jordan Bell/).first().waitFor();
   await capture(lead,"departments");
   const editor=await login("editor","/language-learning/academic");
   await editor.getByRole("heading",{name:"Academic publishing"}).waitFor();
   await capture(editor,"editor");
 }
 else{
  const button=(p,name)=>p.getByRole("button",{name,exact:true});
  const link=(p,name)=>p.getByRole("link",{name,exact:true});
  const tab=async(p,name)=>{
    const t=p.getByRole("navigation",{name:"Department sections"}).getByRole("link",{name,exact:true});
    await t.click();
    await p.getByRole("heading",{name,exact:true}).waitFor();
    await p.getByRole("searchbox").waitFor();
    await p.waitForLoadState("networkidle");
  };
  async function natural(who,home){
    const p=await login(who,null);
    await p.waitForURL(origin+home);
    await p.getByTitle("Account and workspaces").first().click();
    const switcher=p.getByRole("navigation",{name:"Switch workspace"});
    await switcher.waitFor();
    const entry=switcher.getByRole("link",{name:"Department workspace",exact:true});
    if(who==="reserved"){
      assert.equal(await entry.count(),0);
      await p.keyboard.press("Escape");
    }else{
      await entry.click();
      await p.waitForURL(origin+dept);
    }
    return p;
  }
  async function start(who){
    const p=await natural(who,["director","operations"].includes(who)?staff:"/language-learning/academic");
    await p.getByRole("navigation",{name:"Department sections"}).waitFor();
    return p;
  }
  async function switchTo(p,text){
    const chooser=p.getByRole("combobox",{name:"Current responsibility"});
    const key=await chooser.locator("option").filter({hasText:text}).getAttribute("value");
    await chooser.selectOption(key);
    await p.waitForURL(url=>url.searchParams.get("scope")===key);
    await p.getByRole("navigation",{name:"Department sections"}).waitFor();
    await p.waitForLoadState("networkidle");
  }
  async function denied(p,url){
    await p.goto(origin+url);
    await p.getByRole("heading",{name:"Workspace access"}).waitFor();
    assert.equal(await p.getByRole("navigation",{name:"Department sections"}).count(),0);
  }
  const root=await login("executive",null);
  await root.waitForURL(origin+dashboard);
  const menu=root.getByRole("navigation",{name:"Control Center",exact:true});
  await menu.getByRole("link",{name:"Departments",exact:true}).click();
  await root.getByText(/Open workspace/).first().waitFor();
  assert.equal(await root.getByRole("link",{name:/Open workspace/}).count(),3);
  await capture(root,"departments");
  await menu.getByRole("link",{name:"Department workspace",exact:true}).click();
  await root.getByText("English publishing pipeline").waitFor();
  await capture(root,"executive");
  await switchTo(root,"Operations");
  await root.getByText("Failed email deliveries").waitFor();
  await capture(root,"operations");
  await switchTo(root,"Trust");
  await root.getByText("Platform suspensions").waitFor();
  await capture(root,"trust");

  const lead=await start("director");
  await lead.getByText("English publishing pipeline").waitFor();
  await lead.getByText("Academic reviewer",{exact:true}).waitFor();
  assert.equal(await lead.locator("a[href^='/platform/dashboard']").count(),0);
  assert.equal(await lead.getByText("Everyday introductions").count(),0);
  await capture(lead,"director");
  await lead.setViewportSize({width:390,height:920});
  await lead.route("**/management/workspace/**",r=>r.abort(),{times:1});
  await button(lead,"Refresh overview").click();
  await lead.getByRole("alert").filter({has:button(lead,"Retry")}).waitFor();
  await button(lead,"Retry").click();
  await lead.getByText("English publishing pipeline").waitFor();
  await tab(lead,"Current assignments");
  await lead.getByText("Nina Park",{exact:true}).waitFor();
  assert.equal(await lead.getByText(/Morgan West|Jules Gray/).count(),0);
  await capture(lead,"team");
  const input=lead.getByRole("searchbox",{name:/Name or role/});
  await input.fill("Morgan West");
  await input.press("Enter");
  await lead.getByText(/No matches/).waitFor();
  await capture(lead,"empty");
  await tab(lead,"Pending requests");
  await lead.getByText(/Sam Lee/).first().waitFor();
  assert.equal(await button(lead,"Approve").count(),1);
  await button(lead,"Approve").click();
  await button(lead,"Confirm: Approve").click();
  assert(await lead.locator('textarea[name=reason]').evaluate(e=>document.activeElement===e&&!e.validity.valid));
  await capture(lead,"confirmation");
  await button(lead,"Cancel").click();
  await tab(lead,"Staff activity");
  await lead.getByText(/Staff activity/).last().waitFor();
  await capture(lead,"history");
  await denied(lead,dashboard);

  for(const [who,title,section] of [["author","Asking for directions","Drafts & revisions"],["reviewer","Everyday introductions","To review"],["publisher","Talking about yesterday","To publish"]]){
    const editor=await start(who);
    assert.equal(await link(editor,"Current assignments").count(),0);
    await capture(editor,who);
    await tab(editor,section);
    await editor.getByText(title,{exact:false}).first().waitFor();
    await editor.getByRole("link",{name:new RegExp(title)}).click();
    await editor.getByRole("heading",{name:title,exact:true}).waitFor();
    if(who==="reviewer")await capture(editor,"editor");
    await denied(editor,staff);
    await editor.close();
  }
  const dual=await start("dual");
  await switchTo(dual,"Academic Director");
  await dual.getByText("English publishing pipeline").waitFor();
  assert.equal(await link(dual,"Visible materials").count(),0);
  await capture(dual,"dual");
  await switchTo(dual,"Academic Reviewer");
  await dual.getByText("Next in your queue").waitFor();
  assert.equal(await dual.getByText("English publishing pipeline").count(),0);
  await tab(dual,"To review");
  await dual.getByText(/Everyday introductions/).first().waitFor();
  await dual.goto(origin+dept+"?scope=oversight-trust");
  await dual.getByText(/This responsibility is unavailable/).waitFor();
  assert.equal(await dual.getByText("Platform suspensions").count(),0);

  const limited=await start("operations");
  await limited.getByText(/Department titles remain reserved/).waitFor();
  assert.equal(await limited.locator('a[href="/platform/operations"]').count(),0);
  assert.equal(await limited.getByText("Platform-wide signals").count(),0);
  await capture(limited,"limited");
  await denied(limited,"/platform/operations");
  const reserved=await natural("reserved","/settings/notifications");
  await denied(reserved,dept);
  await capture(reserved,"reserved");
  await root.getByTitle("Account and workspaces").first().click();
  await button(root,"Sign out").click();
  await root.waitForURL(origin+"/login");
  await root.goto(origin+dept);
  await link(root,"Sign in to continue").waitFor();
  assert.equal(await root.getByText("Platform suspensions").count(),0);
  assert.deepEqual(errors,[]);
  console.log("G5 independent, combined, reserved, restricted and executive Chrome journeys passed");
}
} finally {await browser.close()}
