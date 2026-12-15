// Local QA only. Capture synthetic accounts, never passwords, personal sessions or classroom media.
import {chromium} from "playwright";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";
const phase=process.argv[2],before=phase==="before";
assert.ok(before||phase==="after");
const host=before?"http://localhost:3457":"http://localhost:3467";
const suite=process.argv[3]==="form-review"?"english-form-review":"english-workspace-ui";
const dir=join("D:/T-Career-Development/classroom-qa-temp",suite,phase);
await mkdir(dir,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),results=[],failures=[];
const L="/language-learning",T="/instructor/language-teaching", archived="268a4443-2157-5651-bca5-43ad662756d4";
try{
for(const [role,pair,root] of [["instructor","qa-canvasowner",T],["student","qa-canvasowner",L],["student","qa-moveeduauto",L],["moderator","qa-moveeducation",L]]){
 const ctx=await browser.newContext(),p=await ctx.newPage();const errors=[];p.on("pageerror",e=>errors.push(e.name));
 const cred=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json"),"utf8"));
 const dest=role==="moderator"?"/review/english-teacher-ratings":root+"/dashboard";
 await p.goto(host+"/login?next="+encodeURIComponent(dest));await p.locator("[name=email]").fill(cred.email);await p.locator("[name=password]").fill(cred.password);
 await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(host+dest);
 const list=role==="moderator"?[["moderation",dest]]:pair==="qa-moveeduauto"?[["plan",L+"/plan"],["continue",L+"/continue"],["practice-history",L+"/practice/history"],["practice",L+"/practice"],["courses",L+"/courses"],["course","/courses/local-english-requests-qa-moveeduauto"],["reviews",L+"/reviews"]]:
 [["dashboard",dest],["lessons",root+"/lessons"],["materials",root+"/lessons/"+archived+"/materials"],["lesson-details",root+"/lessons/"+archived],["homework",root+"/progress?view=homework&demo=1"],["feedback",root+"/progress?view=feedback&demo=1"],["vocabulary",root+"/progress?view=words&demo=1"],["grammar",root+"/progress?view=corrections&demo=1"],["records",root+"/progress?view=people&demo=1"],["messages",L+"/messages"],...(role==="instructor"?[["availability",T+"/availability"],["preparation",T+"/preparation"],["offer",T],["reviews",T+"/reviews"],["notifications","/settings/notifications"]]:[["preferences",L],["directory",L+"/teachers"],["profile",L+"/teachers/888ff289-c3e7-539f-80aa-c12e47b06b2a"],["placement",L+"/placement"],["results",L+"/placement/history"]])];
 if(pair==="qa-moveeduauto"){
  await p.goto(host+L+"/practice/history");const item=p.locator('a[href*="/practice/attempt/"]').first();await item.waitFor();list.push(["result",await item.getAttribute("href")]);
  await p.goto(host+"/courses/local-english-requests-qa-moveeduauto");await p.getByRole("button",{name:"Continue learning",exact:true}).first().click();await p.waitForURL("**/learn/**");list.push(["player",new URL(p.url()).pathname]);
 }
 for(const [slug,path] of list){
  const name=role+"-"+slug;
  await p.setViewportSize({width:1280,height:850});
  await p.goto(host+path);await p.waitForLoadState("networkidle",{timeout:6000}).catch(()=>{});
  if(slug==="materials")await p.locator("#homework").evaluate(el=>{if(el instanceof HTMLDetailsElement)el.open=true}).catch(()=>{});
  for(const width of (before?[1280,390]:[1280,820,390])){
   await p.setViewportSize({width,height:850});
   for(const theme of (before?["light"]:["light","dark"])){
    await p.emulateMedia({colorScheme:theme});await p.evaluate(d=>document.documentElement.classList.toggle("dark",d),theme==="dark");
    await p.evaluate(()=>document.fonts.ready);
    const overflow=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    if(!before&&overflow>1)failures.push(name+" overflow "+width+" "+theme+" "+overflow);
    if(p.url().includes("/login")||!(await p.locator("h1,h2").count()))failures.push(name+" missing page");
    const image=name+"-"+width+"-"+theme+".jpg";
    await p.screenshot({path:join(dir,image),type:"jpeg",quality:65,animations:"disabled"});
    results.push({name,width,theme,image,overflow});
    if(!before&&slug==="dashboard"){
     const queue=p.getByRole("heading",{name:/^(Upcoming lessons|Current lesson)$/});
     await queue.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
     await p.screenshot({path:join(dir,name+"-queue-"+width+"-"+theme+".jpg"),type:"jpeg",quality:76});
     await p.evaluate(()=>window.scrollTo({top:0,behavior:"instant"}));
    }
   }
  }
  if(!before&&slug==="dashboard"){
   const nav=p.getByRole("navigation",{name:"English learning",exact:true});
   const trigger=nav.locator("summary");await trigger.focus();await trigger.press("Enter");
   assert.equal(await nav.locator("details").getAttribute("open"),"");
   await trigger.press("Escape");assert.equal(await nav.locator("details").getAttribute("open"),null);
   assert.ok(await trigger.evaluate(el=>el===document.activeElement));
   if(role==="instructor"){
    const action=p.getByRole("navigation",{name:"Manage teaching"});await action.getByRole("link",{name:"Manage availability"}).click();await p.waitForURL("**/availability");
    await nav.getByRole("link",{name:"Preparation",exact:true}).click();await p.waitForURL("**/preparation");
    await nav.getByRole("link",{name:"Teaching dashboard",exact:true}).click();await p.waitForURL("**/dashboard");
   }
  }
  console.log(name,"checked");
 }
 if(errors.length)failures.push(role+" browser: "+[...new Set(errors)].join(","));
 await ctx.close();
}
}finally{await browser.close();await writeFile(join(dir,"index.json"),JSON.stringify({results,failures},null,2))}
console.log(results.length+" views;",failures);assert.equal(failures.length,0);
