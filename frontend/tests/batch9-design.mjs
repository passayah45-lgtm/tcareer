import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const before=process.argv.includes("--before");
const origin="http://127.0.0.1:"+(before?3516:3518);
const dir=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(dir?.startsWith("D:\\T-Career-Development\\evidence\\"));
console.log("Evidence:",dir);
for(const channel of before?["chrome"]:["chrome","msedge"]){
 const browser=await chromium.launch({channel});
 try{
 for(const [role,fixture] of Object.entries({publisher:"academic-publish-qa",author:"academic-author-qa",reviewer:"academic-review-qa",learner:"student-qa-moveeducation"})){
  const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",fixture+".json"),"utf8"));
  const p=await browser.newPage();
  await p.route(u=>u.origin!==origin,r=>r.abort());
  const root="/language-learning/",academic=root+"academic",career=root+"career-english",manage=career+"/manage";
  const start=role==="learner"?career:role==="publisher"?manage:academic;
  await p.goto(origin+"/login?next="+encodeURIComponent(start));
  await p.locator("#login-email").fill(account.email);await p.locator("#login-password").fill(account.password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+start);
  if(!before){
   assert.equal(await p.getByRole("link",{name:"Jobs",exact:true}).first().getAttribute("aria-current"),null);
   if(role!=="learner"){
    await p.getByTitle("Account and workspaces").click();
    const menu=p.getByRole("navigation",{name:"Switch workspace"});
    await menu.getByRole("link",{name:"Academic publishing",exact:true}).waitFor();
    assert.equal(await menu.getByRole("link",{name:"Professional categories",exact:true}).count(),role==="publisher"?1:0);
    await menu.getByRole("link",{name:role==="publisher"?"Professional categories":"Academic publishing",exact:true}).click();
    await p.waitForURL(origin+start);
    assert.equal(await p.locator("footer:visible").count(),0);
   }
  }
  async function capture(view){
   for(const width of before?[1280]:[1280,820,390])for(const theme of before?["light"]:["light","dark"]){
    await p.setViewportSize({width,height:900});await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
    await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),view+" overflow "+width);
    await p.screenshot({path:join(dir,[channel,role,view,width,theme].join("-")+".png"),fullPage:true});
   }
  }
  if(role==="learner"){
   const subject=p.getByRole("link",{name:/Education and Research/}).first();await subject.waitFor();await capture("catalogue");await subject.click();
   await p.getByRole("link",{name:/Museum labels English/}).first().waitFor();await capture("category");
   await p.goto(origin+manage);await p.getByRole("alert").waitFor();assert.equal(await p.getByRole("button",{name:"Add category"}).count(),0);
  }else if(role==="publisher"){
   const add=p.getByRole("button",{name:"Add category"});await add.waitFor();await capture("management");await add.click();
   if(!before){await p.getByLabel("Category icon").selectOption("plane");await p.getByLabel("Category name").fill("Unsaved preview");}
   await capture("edit");await p.getByRole("button",{name:"Cancel",exact:true}).click();
  }else if(role==="author"){
   await p.getByRole("button",{name:"New material"}).click();await p.getByLabel("Material type").selectOption("curriculum");
   if(!before){const group=p.getByRole("group",{name:/Professional categories/}).first();await group.getByRole("searchbox").fill("Education");await group.getByRole("checkbox").first().check();await group.getByRole("searchbox").fill("nothing matches this");assert.ok(await group.getByRole("button",{name:/Remove Education/}).isVisible());
    await p.getByRole("group",{name:/Reviewed LMS courses/}).getByRole("checkbox").first().check();
    assert.equal(await group.locator("legend .field-mark-required").count(),1);
    await p.getByRole("button",{name:"Curriculum and modules",exact:true}).click();await p.getByRole("button",{name:"Overview",exact:true}).click();
    assert.ok(await group.getByRole("button",{name:/Remove Education/}).isVisible());}
   await capture("authoring");
  }else{
   await p.getByRole("button",{name:"Curricula",exact:true}).click();
   const row=p.getByRole("button",{name:/Museum labels.*Published/i}).first();await row.click();
   await p.getByRole("heading",{name:/Museum labels/}).first().waitFor();await capture("overview");
   if(!before){assert.equal(await p.locator(".required-fields-key").count(),0);await p.getByRole("button",{name:"Review and publication history",exact:true}).click();await p.getByRole("button",{name:/Edition 1/}).first().click();await p.getByRole("heading",{name:/Museum labels/,level:3}).waitFor();}
  }
  await p.close();console.log(channel,role,"passed");
 }
 }finally{await browser.close();}
}
