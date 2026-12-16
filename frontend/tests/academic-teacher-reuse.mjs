import assert from "node:assert/strict";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const [id,mode="classroom"]=process.argv.slice(2);assert.match(id,/^[0-9a-f-]{36}$/);
const finish=process.argv.includes("--finish-existing");
if(finish){assert.equal(mode,"homework");assert.match(process.env.BATCH6_CLOCK_PAIR||"",/^qa-suite[0-9a-f]{8}clock$/);}
const origin=previewOrigin("http://localhost:3481"),browsers=[];
const dir=await mkdtemp(join(tmpdir(),"academic-media-")),video=join(dir,"sample.y4m");
if(mode!=="homework"){
 const frames=[Buffer.from("YUV4MPEG2 W320 H240 F15:1 Ip A1:1 C420jpeg\n")];
 for(let i=0;i<30;i++){const frame=Buffer.alloc(320*240*3/2,128);for(let y=0;y<240;y++)for(let x=0;x<320;x++)frame[y*320+x]=16+(x+y+3*i)%220;
 frames.push(Buffer.from("FRAME\n"),frame);}await writeFile(video,Buffer.concat(frames));
}
const title="Demo: Introducing yourself",button=(p,name)=>p.getByRole("button",{name,exact:true});
const path=role=>(role==="instructor"?"/instructor/language-teaching":"/language-learning")+"/lessons/"+id;
async function joinRoom(role,width){
 const browser=await chromium.launch({channel:"chrome",args:["--use-fake-device-for-media-stream","--autoplay-policy=no-user-gesture-required","--disable-accelerated-video-encode","--disable-accelerated-video-decode",...(mode==="homework"?[]:["--use-file-for-fake-video-capture="+video])]});browsers.push(browser);
 const ctx=await browser.newContext({permissions:["camera","microphone"],viewport:{width,height:850},hasTouch:width<500,isMobile:width<500});
 const p=await ctx.newPage();const pair=process.env.BATCH6_CLOCK_PAIR;
 if(pair)assert.match(pair,/^qa-suite[0-9a-f]{8}clock$/);
 const email=role+"-"+(pair||(mode==="homework"?"qa-suiteacademic":"qa-suiteacademictools"));
 const cred=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",email+".json"),"utf8"));
 assert.equal(cred.email,email+"@classroom.example.test");
 const route=path(role)+(mode==="homework"?"/materials":"/classroom");await p.goto(origin+"/login?next="+encodeURIComponent(route));
 await p.locator("[name=email]").fill(cred.email);await p.locator("[name=password]").fill(cred.password);
 await button(p,"Sign in").click();await p.waitForURL(origin+route);
 if(mode!=="homework"){await button(p,"Enter Classroom").click();await button(p,"Leave classroom").waitFor();
 for(const name of ["Camera","Microphone"]){const control=button(p,name);
 if(await control.getAttribute("aria-pressed")!=="true")await control.click();
 await p.locator('button[aria-pressed="true"]').filter({hasText:name}).waitFor();}}
 return p;
}
async function selectTemplate(p){
 await p.getByText("Use a published teaching resource",{exact:true}).click();
 await p.getByLabel("Published activity").selectOption({label:"A1: "+title});
 await button(p,"Use in this draft").click();await p.waitForFunction(
 t=>document.querySelector('[name=title]')?.value===t,title);
}
try{
 const t=await joinRoom("instructor",1280),l=await joinRoom("student",390);
 if(mode!=="homework"){
 for(const p of [t,l])try{await p.waitForFunction(()=>{const peer=document.querySelector('section[aria-label="Trial classroom"] figure[data-self="false"]');
 const video=peer?.querySelector("video");return video?.videoWidth>0&&video.currentTime>0.1&&peer?.querySelector("audio")?.currentTime>0.1;});}
 catch(error){for(const page of [t,l])console.log("Media diagnostics:",await page.locator("figure").evaluateAll(tiles=>tiles.map(tile=>({self:tile.dataset.self,media:[...tile.querySelectorAll("video,audio")].map(el=>[el.tagName,el.readyState,el.currentTime,el.videoWidth])}))));throw error;}
 console.log("Remote video and audio received by both roles on the academic preview.");
 await button(t,"Activities").click();await button(t,"Add activity").click();await selectTemplate(t);
 await button(t,"Save and start").click();await button(t,"End activity").waitFor();
 await l.getByRole("region",{name:"Lesson activities"}).getByText("We __ classmates.",{exact:false}).first().waitFor();
 assert.equal(await l.getByText("Private guide",{exact:true}).count(),0);}
 const hw=await t.context().newPage();await hw.goto(origin+path("instructor")+"/materials#homework");
 if(!finish){await button(hw,"New assignment").click();await selectTemplate(hw);
 await button(hw,"Assign homework").click();await hw.getByText("Homework assigned.",{exact:true}).waitFor();}
 const work=await l.context().newPage();await work.goto(origin+path("student")+"/materials#homework");
 await work.getByRole("button",{name:new RegExp(title+".*Assigned","i")}).first().click();
 await work.getByText("We __ classmates.",{exact:false}).first().waitFor();
 if(finish){
  const section=work.locator("#homework");
  for(const [prompt,answer] of [["We __ classmates.","are"],["I __ a new student.","am"]]){
   await section.getByRole("group",{name:prompt}).getByLabel("Your answer",{exact:true}).fill(answer);
  }
  await button(section,"Submit homework").click();await section.getByText("Homework submitted.",{exact:true}).waitFor();
  await hw.reload();await hw.getByRole("button",{name:new RegExp(title+".*Submitted","i")}).click();
  const review="You used the plural form of be correctly.";
  await hw.getByLabel("Homework feedback").fill(review);await button(hw,"Save private review").click();
  await hw.getByText("Private review saved.",{exact:true}).waitFor();
  await work.reload();await work.getByRole("button",{name:new RegExp(title,"i")}).click();
  await work.getByText("Submitted answer:",{exact:true}).first().waitFor();assert.equal(await work.getByText(review,{exact:true}).count(),0);
  await button(hw,"Release feedback").click();await hw.getByText("Feedback released.",{exact:true}).waitFor();
  await work.reload();await work.getByRole("button",{name:new RegExp(title+".*Reviewed","i")}).click();
  await work.getByText(review,{exact:true}).waitFor();
  await hw.goto(origin+"/instructor/language-teaching/dashboard");await hw.getByRole("link",{name:"My learners",exact:true}).first().click();
  const record=hw.getByRole("article").filter({has:hw.locator('a[href*="'+id+'"]')});
  await record.getByRole("link",{name:"Lesson history",exact:true}).click();
  await hw.getByRole("article").filter({has:hw.locator('a[href*="'+id+'"]')}).getByText(/Homework: Reviewed/i).waitFor();
  console.log("Same normal-clock lesson: homework submitted, private review withheld, published work reloaded and linked teacher records verified.");
 }
 console.log("Two-role Chrome reuse passed:",mode,"; published activity independently assigned as homework and opened on mobile.");
}finally{for(const browser of browsers)await browser.close();await rm(dir,{recursive:true,force:true})}
