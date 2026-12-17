import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3503"),before=process.argv.includes("--before");
const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suitecoursereadertwo.json"),"utf8"));
assert.match(account.email,/qa-suitecoursereadertwo@classroom\.example\.test$/);
const course="/courses/local-english-requests-qa-moveeducation",stage=before?"before":"after";
const channel=process.argv.includes("--edge")?"msedge":"chrome";
const b=await chromium.launch({channel,args:["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"]});
try{
 const ctx=await b.newContext({viewport:{width:1280,height:830},permissions:["microphone"]}),page=await ctx.newPage();
 page.on("response",r=>{const path=new URL(r.url()).pathname;if(r.status()>=400&&path.includes("/api/v1/"))console.log("QA status",r.status(),path.replace(/[a-f0-9-]{36}/ig,"lesson"));});
 await ctx.addInitScript(()=>{const devices=navigator.mediaDevices;if(!devices)return;
  const real=devices.getUserMedia.bind(devices);window.qaMic={calls:0,deny:false,tracks:[]};
  devices.getUserMedia=async constraints=>{window.qaMic.calls++;if(window.qaMic.deny)throw new DOMException("Test permission","NotAllowedError");const stream=await real(constraints);window.qaMic.tracks.push(...stream.getTracks());return stream};});
 const errors=[];page.on("pageerror",e=>errors.push(e.name));
 const btn=n=>page.getByRole("button",{name:n,exact:true}),link=n=>page.getByRole("link",{name:n,exact:true});
 async function shot(name){for(const width of [1280,820,390])for(const theme of ["light","dark"]){
 await page.setViewportSize({width,height:820});await page.emulateMedia({colorScheme:theme});
 await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+" overflow");
 await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,[stage,channel,name,width,theme].join("-")+".png"),fullPage:true,animations:"disabled"});
 }await page.setViewportSize({width:1280,height:830});}
 await page.goto(origin+"/login?next="+encodeURIComponent(course));await page.getByLabel("Email address",{exact:true}).fill(account.email);
 await page.locator("[name=password]").fill(account.password);await btn("Sign in").click();await page.waitForURL(origin+course);
 const enter=page.getByRole("button",{name:/^(Start|Continue) learning$/}).or(link("Review course"));
 await enter.or(btn("Enroll for free")).waitFor();if(await btn("Enroll for free").isVisible())await btn("Enroll for free").click();
 await enter.click();await btn("Ask AI tutor").click();
 const input=page.getByLabel("Question about this lesson");
 if(!before)await page.waitForFunction(()=>document.activeElement?.getAttribute("placeholder")==="Ask about this lesson...");
 console.log("Opening focus",await input.evaluate(e=>e===document.activeElement));
 if(!before){await page.keyboard.type("Opening focus");assert.equal(await input.inputValue(),"Opening focus");await input.press("Control+a");await input.press("Backspace");}
 await input.click();await input.pressSequentially("Could you help?");await input.press("Backspace");
 assert.equal(await input.inputValue(),"Could you help");
 await input.press("Control+a");await input.press("Control+c");await input.press("End");await input.press("Control+v");
 assert.equal(await input.inputValue(),"Could you helpCould you help");await input.press("Control+a");await input.press("Backspace");
 assert.ok(await btn("Send").isDisabled());await input.pressSequentially("Explain a polite request.");
 const flags=await input.evaluate(e=>{const r=e.getBoundingClientRect();return {focus:e===document.activeElement,hit:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e,readOnly:e.readOnly,disabled:e.disabled,pointer:getComputedStyle(e).pointerEvents}});
 assert.ok(flags.focus&&flags.hit&&!flags.readOnly&&!flags.disabled&&flags.pointer!=="none");console.log("Input diagnostics",flags);
 let intercepted;const pending=new Promise(resolve=>{intercepted=resolve});
 await page.route("**/ai/learning/course-tutor/",r=>{intercepted(r)},{times:1});await btn("Send").click();const request=await pending;assert.ok(await btn("...").isDisabled());assert.ok(await input.isEditable());await request.abort();await page.getByText(/The tutor is unavailable/).waitFor();assert.equal(await input.inputValue(),"Explain a polite request.");
 await btn("Send").click();await page.getByText(/Mock AI response/).waitFor();await shot("tutor");
 await page.goto(origin+"/language-learning/practice?category=speaking");
 await page.getByRole("button",{name:/Open practice|Resume practice/}).first().click();
 await page.getByLabel("Your reflection").fill("A disposable practice response.");await btn("Save draft").click();await page.getByText("Draft saved.",{exact:true}).waitFor();
 const attempt=page.url();await page.reload();assert.equal(await page.getByLabel("Your reflection").inputValue(),"A disposable practice response.");
 await shot("practice");
 const uploads=[];const observe=r=>{if(["POST","PUT","PATCH"].includes(r.method()))uploads.push(r.method())};page.on("request",observe);
 assert.equal(await page.evaluate(()=>window.qaMic.calls),0);
 await btn("Prepare voice rehearsal").click();assert.equal(await page.evaluate(()=>window.qaMic.calls),0);
 await page.evaluate(()=>{window.qaMic.deny=true});await btn("Start recording").click();await page.getByText(/Microphone unavailable/).waitFor();
 await page.evaluate(()=>{window.qaMic.deny=false});await btn("Start recording").click();await page.getByText(/Recording 0+:0[1-9]/).waitFor();await btn("Stop recording").click();await page.getByLabel("Review voice recording").waitFor();assert.match(await page.getByLabel("Review voice recording").getAttribute("src"),/^blob:/);await btn("Discard recording").click();page.off("request",observe);assert.deepEqual(uploads,[]);assert.ok(await page.evaluate(()=>window.qaMic.tracks.length>0&&window.qaMic.tracks.every(t=>t.readyState==="ended")));
 await page.goto(origin+"/language-learning/continue");const resume=page.locator('a[href="'+new URL(attempt).pathname+'"]');await resume.waitFor();if(!before){await page.getByLabel("Activity type").selectOption("Independent practice");await resume.waitFor();assert.match(await resume.textContent(),/1 response saved/);}await shot("continue");await resume.click();
 await btn("Finish practice").click();await page.getByText("Practice finished.",{exact:true}).waitFor();
 const loaded=page.waitForResponse(r=>r.ok()&&r.url().includes("/english/study/plan/"));await page.goto(origin+"/language-learning/continue");await loaded;await page.getByRole("heading",{name:"Continue learning",exact:true}).waitFor();await page.getByText("Loading learning plan...").waitFor({state:"hidden"});assert.equal(await resume.count(),0);
 await page.goto(origin+"/ai/learning/plans");await btn("Generate plan").click();await page.getByText(/Simulated plan preview/).waitFor();await shot("plan");
 await link("Plan history").click();await page.getByText("Review plan",{exact:true}).first().waitFor();await shot("history");
 if(!before){await page.getByLabel("Search recent records").fill("nothing-matches-this-string");await page.getByText("No recent records match these filters.").waitFor();await page.getByLabel("Search recent records").fill("");await page.getByText("Review plan",{exact:true}).first().click();await link("Tutor sessions").click();await page.getByText("Read response",{exact:true}).first().click();await page.getByText(/Mock AI response/).first().waitFor();await link("Quiz feedback").click();await page.getByText(/No quiz feedback yet/).waitFor();}
 assert.deepEqual(errors,[]);console.log("PASS",stage,channel,process.env.TCAREER_EVIDENCE_DIR);
}finally{await b.close();}
