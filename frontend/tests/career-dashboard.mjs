import {chromium} from "playwright";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {spawn} from "node:child_process";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
import {localOrigin} from "./local-origin.mjs";

const mode = process.argv[2], before=mode==="before";
const out=process.env.TCAREER_EVIDENCE_DIR;
assert(["before","after"].includes(mode) && out);
const folder="D:/T-Career-Development/cd1-1214/private";
const browser=await chromium.launch({channel:process.env.TCAREER_QA_BROWSER||"chrome"});
let origin="http://127.0.0.1:3586", child, proxy;
const errors=[];
const ownedIds=[];
async function login(fresh){
  const p=await browser.newPage({viewport:{width:1280,height:920}});
  p.setDefaultTimeout(15000);
  p.on("pageerror",err=>errors.push(err.name));
  p.on("response",r=>{if(r.status()>=500) errors.push(new URL(r.url()).pathname)});
  const file=await readFile(join(folder,fresh?"new-learner.txt":"student.txt"),"utf8");
  const [email,password]=fresh?["sam@cd.example.test",file]:file.trim().split(/\r?\n/);
  await p.goto(origin+(fresh?"/login":"/login?next=/dashboard"));
  await p.locator("input[type=email]").fill(email);
  await p.locator("input[name=password]").fill(password.trim());
  const reply=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/jobs/student/dashboard/"));
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  const r=await reply;
  assert.equal(r.status(),200);
  const {data}=await r.json();
  console.log(mode,fresh?"new":"returning",data.skills_total??data.skills_summary.length,
              data.upcoming_interviews_total??data.upcoming_interviews.length,data.career_goals.open_to_work);
  await p.waitForLoadState("networkidle");
  return {p,data};
}
async function capture(p,name){
  for(const width of [1280,820,390]){
    await p.setViewportSize({width,height:920});
    if(!before && name==="returning-today"){
      const shortcut=p.locator("#main-content a").filter({hasText:/Up next ·|Due ·|In progress ·/});
      if(await shortcut.count())assert.equal(await shortcut.isVisible(),width<=960);
    }
    for(const theme of ["light","dark"]){
      await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
      await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
      await p.evaluate(()=>document.fonts.ready);
      await p.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished)));
      const over=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
      if(!before)assert(over<=1,name+" horizontal overflow "+over);
      await p.screenshot({path:join(out,[mode,name,width,theme].join("-")+".png"),fullPage:true});
    }
  }
  await p.setViewportSize({width:1280,height:920});
}
async function verify(p,data,fresh){
  const main=p.locator("#main-content").getByRole("navigation",{name:"Dashboard sections"}).locator("..");
  const section=p.getByRole("navigation",{name:"Dashboard sections"});
  const link=name=>section.getByRole("link",{name,exact:true});
  const snapshot=async name=>{
    const current=link(name);
    await p.locator('nav[aria-label="Dashboard sections"] a[aria-current="page"]').filter({hasText:name}).waitFor();
    await main.locator("section").first().waitFor();
    assert.equal(await current.getAttribute("aria-current"),"page");
    const titles=await main.getByRole("heading",{level:1}).allTextContents();
    assert.deepEqual(titles,["Career dashboard"]);
    const inbox=p.getByRole("button",{name:"Notifications",exact:true}).first();
    assert.equal(await inbox.getAttribute("title"),(name==="Career"?"Career":"Learning")+" notifications");
    const html=await main.innerText();
    assert.doesNotMatch(html,/undefined|NaN|Invalid Date|\bnull\b|\[object Object\]/i);
    assert.equal(await main.locator('a:not([href]),a[href=""],a[href="#"]').count(),0);
    assert((await main.getByRole("link").evaluateAll(links=>links.every(l=>l.innerText.trim()&&l.origin===location.origin))));
    assert.equal(await p.getByRole("main").count(),1);
    if(fresh){
      assert.doesNotMatch(html,/Alex|Morgan|Analyst resume|Grouping results|Become a data analyst|Data analysis foundations/i);
      const dom=await main.innerHTML();
      for(const id of ownedIds)assert(!dom.includes(id)&&!JSON.stringify(data).includes(id));
      assert.equal(data.schedule.events.length+data.applications.length+data.saved_jobs.length+data.courses.items.length,0);
      assert.equal(data.development.goal,null);
      assert.equal(data.resume_id,null);
    }
    await capture(p,(fresh?"new":"returning")+"-"+name.toLowerCase());
    console.log("verified",name,"links",await main.getByRole("link").count());
    return html;
  };
  assert.equal(data.skills_total,fresh?0:15);
  assert.equal(data.applications_submitted,fresh?0:8);
  assert.equal(data.career_goals.open_to_work,false);
  assert.doesNotMatch(JSON.stringify(data),/meeting_url|cover_letter|provider_cost|answer_key/);
  const today=await snapshot("Today");
  if(!fresh){
    ownedIds.push(data.resume_id,data.development.goal.id,...[...data.applications,...data.schedule.events,
      ...data.courses.items,...data.saved_jobs].map(row=>row.id));
    assert(ownedIds.every(id=>typeof id==="string"&&id.length>10));
    assert.match(today,/Grouping results/);
    assert.match(today,/Asia\/Kolkata/);
    assert.equal(await main.getByRole("link",{name:/My Homework/}).count(),1);
    assert.equal(await main.getByRole("link",{name:/Lesson Feedback/}).count(),1);
  }else assert.match(today,/Browse courses/);
  await link("Learning").focus();
  assert(await link("Learning").evaluate(el=>el.matches(":focus")));
  await p.keyboard.press("Enter");
  const learning=await snapshot("Learning");
  if(!fresh){
    assert.match(learning,/15 listed/);
    assert.match(learning,/8 of 8 available/);
    assert.match(learning,/4 of 4 available/);
    assert.match(learning,/Simulation only/);
    assert.match(learning,/2 of 4 lessons/);
    const target=data.courses.items[0];
    assert.equal(await main.getByRole("link",{name:/Grouping results/}).first().getAttribute("href"),
      "/learn/"+target.course__slug+"/"+target.next.id);
  }
  await link("Career").click();
  const career=await snapshot("Career");
  await p.getByTitle("Account and workspaces").click();
  const menu=p.getByRole("navigation",{name:"Workspace header"});
  assert.doesNotMatch(await menu.innerText(),/Control Center|Recruiter dashboard|Instructor dashboard|Staff and access/i);
  await p.keyboard.press("Escape");
  await p.getByRole("button",{name:"Notifications",exact:true}).click();
  await p.getByRole("button",{name:"Close notifications"}).click();
  assert.match(career,/Open to work: Off/);
  if(!fresh){
    assert.match(career,/Public profile: On/);
    assert.match(career,/Analyst resume/);
    assert.match(career,/75%/);
    assert.match(career,/interview scheduled · 7/i);
    assert.match(career,/Saved jobs \(3\)/);
    assert.match(career,/Data analysis foundations/);
    await link("Today").click();
    const event=data.schedule.events.find(e=>e.kind==="interview");
    await main.locator('#schedule a[href="'+event.href+'"]').click();
    await p.getByRole("heading",{name:"Interviews and attachments"}).waitFor();
    assert.equal(await p.getByRole("heading",{level:2,name:event.title}).count(),1);
    await p.goBack();
    await main.getByText("Grouping results",{exact:false}).first().waitFor();
    await main.getByRole("link",{name:/Open lesson/}).click();
    await p.waitForURL("**/learn/**");
    await p.getByText("Grouping results",{exact:true}).first().waitFor();
  }else{
    await p.route("**/jobs/student/dashboard/**",r=>r.abort(),{times:1});
    await p.reload();
    await p.getByRole("button",{name:"Retry",exact:true}).click();
    await main.getByText("Open to work: Off",{exact:false}).waitFor();
  }
  await p.goto(origin+"/dashboard");
  await p.getByRole("heading",{name:"My schedule"}).waitFor();
  await p.getByTitle("Account and workspaces").click();
  await p.getByRole("button",{name:"Sign out",exact:true}).click();
  await p.waitForURL(origin+"/login");
  await p.goBack();
  await p.waitForLoadState("networkidle");
  assert.equal(await p.getByRole("heading",{name:"My schedule"}).count(),0);
  assert.doesNotMatch(await p.locator("body").innerText(),/Analyst resume|Grouping results|Welcome back, (Sam|Alex)/);
}

try {
  console.log("Evidence",out);
  if(before){
    child=spawn("python",["-B","tools/local_preview/cd_dashboard.py","serve"],{cwd:"..",windowsHide:true,stdio:"ignore"});
    const api="http://127.0.0.1:8303";
    for(let i=0;i<45;i++){
      if(await fetch(api+"/api/v1/notifications/").then(r=>r.status===401).catch(()=>false))break;
      await wait(500);
    }
    proxy=await localOrigin("http://127.0.0.1:3585",api);
    origin=proxy.origin;
  }
  for(const fresh of [false,true]){
    const {p,data}=await login(fresh);
    if(before)await capture(p,fresh?"new":"returning");
    else await verify(p,data,fresh);
    await p.close();
  }
  assert.deepEqual(errors,[]);
}finally{await browser.close();await proxy?.close();child?.kill()}
