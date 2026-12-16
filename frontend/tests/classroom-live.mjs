import assert from "node:assert/strict";
import {chromium} from "playwright";
import {readFile,mkdtemp,writeFile,rm,mkdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
const [id,widthArg="1280",pair="",scenario="av"]=process.argv.slice(2), width=Number(widthArg);
assert.match(id,/^[0-9a-f-]{36}$/);
const origin=process.env.TCAREER_WORKSPACE_REVIEW==="1"?"http://localhost:3467":"http://localhost:3457";
const browsers=[];
const admissions=new Map();
const identities=new Map(),renewedLogin=new Set(),diagnostics=new Map();
function diagnostic(kind){diagnostics.set(kind,(diagnostics.get(kind)||0)+1);}
// Fixed, locally generated moving luminance frames; never use a real camera in CI.
const dir=await mkdtemp(join(tmpdir(),"tcareer-qa-media-")),video=join(dir,"source.y4m");
const frames=[Buffer.from("YUV4MPEG2 W320 H240 F15:1 Ip A1:1 C420jpeg\n")];
for(let n=0;n<30;n++){frames.push(Buffer.from("FRAME\n"));const f=Buffer.alloc(320*240*3/2,128);
  for(let y=0;y<240;y++)for(let x=0;x<320;x++)f[y*320+x]=16+((x+3*n+y)%220);
  frames.push(f);}
await writeFile(video,Buffer.concat(frames));
try{
  async function enter(role){
    const browser=await chromium.launch({channel:"chrome",args:["--use-fake-device-for-media-stream",
      ...(["display","display-baseline","activities","reaction-delivery","interactions","media-chat","screen-share","dashboard-end","move"].includes(scenario)?["--auto-select-tab-capture-source-by-title=T-Career QA presentation","--enable-usermedia-screen-capturing"]:[]),
      "--autoplay-policy=no-user-gesture-required",
      "--disable-accelerated-video-encode","--disable-accelerated-video-decode","--use-file-for-fake-video-capture="+video]});
    browsers.push(browser);
    const ctx=await browser.newContext({permissions:["camera","microphone"],viewport:{width,height:850},
      hasTouch:width<500,isMobile:width<500});
    const page=await ctx.newPage();
    page.on("framenavigated",frame=>{if(frame===page.mainFrame()&&new URL(frame.url()).pathname.endsWith("/classroom"))console.log(role,"top-level classroom navigation");});
    page.on("console",msg=>{if(/full reload/i.test(msg.text()))console.log(role,"development client reported full reload");});
    const cdp=await ctx.newCDPSession(page);await cdp.send("Network.enable");
    const safePath=raw=>{try{const u=new URL(raw);
      return u.hostname==="localhost"||u.hostname==="127.0.0.1"?u.port+u.pathname.replace(/[a-f0-9-]{36}/gi,"[id]"):"external";
    }catch{return "unknown";}};
    cdp.on("Audits.issueAdded",({issue})=>{const d=Object.values(issue.details||{})[0]||{};
      diagnostic(["Chrome",issue.code,d.errorType||d.type||d.performanceIssueType||d.corsErrorStatus?.corsError||"",
        d.request?.url?safePath(d.request.url):""].filter(Boolean).join(" "));});await cdp.send("Audits.enable");
    page.on("response",r=>{if(r.status()>=400)diagnostic("HTTP "+r.status()+" "+safePath(r.url()));});
    page.on("requestfailed",r=>diagnostic("Failed request "+safePath(r.url())+" "+(r.failure()?.errorText||"unknown")));
    page.on("pageerror",e=>diagnostic("Uncaught "+e.name));
    page.on("console",msg=>{
      if(!["warning","error"].includes(msg.type()))return;
      const line=msg.text();
      if(line.startsWith("Failed to load resource")&&msg.location().url){
        diagnostic("Resource message "+safePath(msg.location().url));
      }
      const known=line.match(/^(DataChannel error on (?:lossy|reliable): [^,]{1,45}|publisher data channel '(?:LOSSY|RELIABLE|DATA_TRACK_LOSSY)' closed unexpectedly|Detected `scroll-behavior: smooth`|Failed to load resource: the server responded with a status of \d+)/i);
      diagnostic(known?known[1]:/CORS policy/i.test(line)?"Origin policy blocked response":
        /Failed to load resource/i.test(line)?"Resource unavailable":/WebSocket connection/i.test(line)?"Signaling socket interrupted":
        "Other browser "+msg.type());
    });
    page.on("response",r=>{if(r.ok()&&new URL(r.url()).pathname.endsWith("/auth/token/refresh/")&&admissions.has(role))renewedLogin.add(role);});
    cdp.on("Network.webSocketHandshakeResponseReceived",e=>console.log("handshake",e.response.status));
    page.on("response",async r=>{const path=new URL(r.url()).pathname;if(path.includes("/auth/")&&!r.ok())console.log(role,"auth response",r.status());if(path.includes("/classroom/")&&path.startsWith("/api/")){
      console.log(role,path.endsWith("/renew/")?"renew":path.endsWith("/leave/")?"leave":"admission",r.status());
      if(path.endsWith("/classroom/")&&r.ok())admissions.set(role,(await r.json()).data);}});
    await page.addInitScript(()=>{const Native=window.RTCPeerConnection;
      const Socket=window.WebSocket;window.__classroomConnections=0;window.__qaSignalEvents=[];
      window.WebSocket=class extends Socket{
        constructor(...args){super(...args);if(new URL(args[0],location.href).pathname==="/teaching-sync")window.__teachingSocket=this;
          if(new URL(args[0],location.href).port==="7890"){
          this.addEventListener("open",()=>{window.__classroomSignal=this;window.__classroomConnections++;
            window.__qaSignalEvents.push(["open",Math.round(performance.now())]);});
          this.addEventListener("close",e=>window.__qaSignalEvents.push(["close",e.code,Math.round(performance.now())]));}}
      };
      window.__classroomPeers=[];window.RTCPeerConnection=class extends Native{
        constructor(...args){super(...args);window.__classroomPeers.push(this);this.states=[];
          for(const e of ["iceconnectionstatechange","connectionstatechange","signalingstatechange"])
            this.addEventListener(e,()=>this.states.push([this.connectionState,this.iceConnectionState,this.signalingState]));}
        async addIceCandidate(c){if(c?.candidate){const v=c.candidate.split(" ");
          this.states.push(["remote candidate",v[2],v[4]==="127.0.0.1"?"loopback":"other",v[5]]);}
          return super.addIceCandidate(c);}
      };});
    const path=(role==="student"?"/language-learning/lessons/":"/instructor/language-teaching/lessons/")+id;
    const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+(pair?"-"+pair:"")+".json"),"utf8"));
    const destination=path+(scenario==="owner-check"?"/classroom":"");
    await page.goto(origin+"/login?next="+encodeURIComponent(destination),{timeout:90000});
    await page.locator("[name=email]").fill(creds.email);await page.locator("[name=password]").fill(creds.password);
    const login=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/auth/login/")&&r.request().method()==="POST");
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    const account=(await (await login).json()).data.user;
    assert.ok(account.id&&account.role===role&&account.email===creds.email,"check the authenticated participant identity");
    identities.set(role,account.id);
    await page.waitForURL(origin+destination);console.log(role,"lesson opened");
    if(scenario==="historical-materials"){
      await page.goto(origin+path+"/materials");
      const nav=page.getByRole("navigation",{name:"Saved content"});await nav.waitFor();
      await page.getByRole("button",{name:/Morning routine.*Ended/}).click();
      await page.getByText("Ali reads.",{exact:false}).first().waitFor();
      await page.getByRole("button",{name:/Choose the greeting.*Ended/}).click();await page.getByText("Clear answer.",{exact:true}).waitFor();
      await nav.getByRole("link",{name:"Shared resources",exact:true}).click();
      await page.locator("#shared-resources").getByText("My town.mp4",{exact:true}).waitFor();
      await nav.getByRole("link",{name:"Teaching pages and notes"}).click();
      const pages=page.getByLabel("Saved teaching page");assert.ok(await pages.locator("option").count()>0);
      await page.getByRole("link",{name:"Download notes (TXT)"}).waitFor();
      assert.equal(await page.getByRole("button",{name:"Join Classroom"}).count(),0);
      return page;
    }
    if(["insights-example","insights-rich","insights-reviewed","insights-corrected"].includes(scenario)){
      const started=performance.now();
      await page.getByRole("link",{name:"See lesson insights"}).click();
      const section=page.locator("#lesson-insights");
      await section.getByRole("heading",{name:"Automatic attendance"}).waitFor();
      if(scenario==="insights-corrected"){
        await section.getByText("Updated after teacher review.",{exact:true}).waitFor();
        await section.getByText(/^Partially attended ·/).waitFor();
        assert.equal(await section.getByText("Attended",{exact:true}).count(),1);
      }else if(scenario==="insights-reviewed"){
        await section.getByText("Confirmed by the teacher.",{exact:true}).waitFor();
        await section.getByText(/^Attended ·/).waitFor();
        assert.equal(await section.getByText("Attended",{exact:true}).count(),1);
      }else assert.equal(await section.getByText("Attended",{exact:true}).count(),2);
      await section.getByText(/93\.3%/).waitFor();
      await section.getByText("QA: present simple",{exact:true}).waitFor();
      assert.equal(await section.getByRole("button",{name:["insights-reviewed","insights-corrected"].includes(scenario)?"Correct attendance":"Review attendance"}).count(),role==="instructor"?1:0);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      if(scenario==="insights-rich"){
        const folder=join(process.env.TCAREER_EVIDENCE_DIR||tmpdir(),"classroom-bcg");await mkdir(folder,{recursive:true});
        console.log(role,width,"archive to attendance visible",Math.round(performance.now()-started),"ms");
        await section.getByRole("progressbar",{name:"Attendance coverage"}).waitFor();
        if(role==="instructor"&&width===1280){await section.scrollIntoViewIfNeeded();await page.screenshot({path:join(folder,"insights.png")});}
        await page.getByRole("link",{name:"Teaching pages and notes"}).click();await page.getByAltText("Saved shared whiteboard").waitFor();
        await page.getByRole("link",{name:"Download notes (TXT)"}).waitFor();await page.getByText(/^QA practice: use the present/).waitFor();
        if(role==="student"&&width===390){await page.screenshot({path:join(folder,"archive-navigation.png")});
          await page.getByAltText("Saved shared whiteboard").scrollIntoViewIfNeeded();await page.screenshot({path:join(folder,"archived-materials.png")});}
        await page.getByRole("link",{name:"Activities and results"}).click();await page.getByRole("heading",{name:"Saved activities",exact:true}).waitFor();
        await page.getByRole("button",{name:/QA: daily routines/}).click();
        await page.getByText("Your answer · Incorrect",{exact:true}).waitFor();await page.getByText("Correct answer · Not selected",{exact:true}).waitFor();
        if(role==="student"&&width===1280){await page.getByText("Your answer · Incorrect",{exact:true}).scrollIntoViewIfNeeded();await page.screenshot({path:join(folder,"released-answers.png")});}
        await page.getByRole("link",{name:"Shared resources",exact:true}).click();
        for(const name of ["QA worksheet.pdf","QA color sample.png","QA silent audio.ogg","QA video sample.mp4"])
          await page.locator("#shared-resources").getByText(name,{exact:true}).waitFor();
      }
      await page.getByRole("link",{name:"Chat and shared resources"}).click();
      await page.getByRole("button",{name:"Lesson chat history",exact:true}).click();
      await page.getByRole("heading",{name:/chat|conversation/i}).first().waitFor();
      return page;
    }
    if(scenario==="saved-zones"){
      await page.goto(origin+path+"/classroom");
      const zone=role==="student"?"Asia/Kolkata":"Africa/Conakry",clock=page.locator("time[datetime]").first();
      await clock.waitFor();const start=new Date(await clock.getAttribute("datetime"));
      assert.equal(start.getUTCHours(),22);
      assert.match(await clock.locator("..").innerText(),new RegExp(zone));
      const format=new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"});
      const canonical=s=>s.replace(/\s+/gu," ").trim();
      assert.equal(canonical(await clock.textContent()),canonical(format.formatRange(start,new Date(+start+1800000))));
      return page;
    }
    if(["archived-materials","read-materials","cancelled-history"].includes(scenario)){
      if(scenario==="archived-materials"){
        await page.goto(origin+path+"/classroom");await page.getByText("This lesson has ended. New classroom entry is closed.").waitFor();
        assert.equal(await page.getByRole("button",{name:"Enter Classroom"}).count(),0);
      }
      if(scenario==="cancelled-history"){
        await page.goto(origin+path.split("/").slice(0,-1).join("/"));
        await page.getByRole("button",{name:"In progress",exact:true}).click();
        await page.getByText("No lessons are in progress.").waitFor();
        await page.getByRole("button",{name:"Cancelled",exact:true}).click();
        const detail=page.locator('a[href="'+path+'"]');
        await detail.click();
        assert.equal(await page.getByRole("link",{name:/^(Rejoin|Join) Classroom$/}).count(),0);
      }else await page.goto(origin+path);
      await page.getByRole("link",{name:role==="student"?"Lesson materials":"View saved materials",exact:true}).click();
      try{await page.getByRole("img",{name:"Saved shared whiteboard"}).waitFor();}
      catch(e){console.log("Reader diagnostics",new URL(page.url()).pathname,await page.getByRole("status").allTextContents(),await page.getByRole("heading").allTextContents());throw e;}
      await page.getByRole("link",{name:"Download notes (TXT)"}).waitFor();
      assert.equal(await page.locator("video,[contenteditable=true]").count(),0);
      assert.equal(admissions.has(role),false);
      return page;
    }
    if(role==="instructor"&&scenario==="recovery"){
      await page.goto(origin+"/instructor/language-teaching/preparation");
      await page.getByRole("heading",{name:"Private device rehearsal"}).waitFor();
      await page.getByRole("link",{name:"Prepare next lesson"}).click();
      await page.waitForURL(origin+path+"#private-notes");
      assert.equal(new URL(page.url()).pathname,path);
      await page.getByLabel("Only visible to you").fill("Local fixture: practise greetings.");
      await page.getByRole("button",{name:"Save private notes"}).click();
      await page.getByText("Notes saved privately.").waitFor();await page.reload();
      await page.getByLabel("Only visible to you").waitFor();
      assert.equal(await page.getByLabel("Only visible to you").inputValue(),"Local fixture: practise greetings.");
    }
    if(scenario!=="owner-check")await page.getByRole("link",{name:"Join Classroom"}).click();
    await page.waitForURL(origin+path+"/classroom");
    const check=page.getByRole("region",{name:"Local device check"});
    await page.getByText(new RegExp("Joining as .+ \\("+(role==="student"?"learner":"teacher")+"\\)")).waitFor();
    await check.getByRole("button",{name:"Test camera",exact:true}).waitFor();
    assert.equal(await check.locator("video").evaluate(v=>v.srcObject),null);
    if(scenario==="recovery"){
      const cdp=await page.context().newCDPSession(page);
      const browserContextId=(await cdp.send("Target.getTargetInfo")).targetInfo.browserContextId;
      await cdp.send("Browser.setPermission",{permission:{name:"camera"},setting:"denied",origin,browserContextId});
      await check.getByRole("button",{name:"Test camera",exact:true}).click();
      await check.getByText("Device unavailable. Check browser permissions or select another device.").waitFor();
      await cdp.send("Browser.setPermission",{permission:{name:"camera"},setting:"granted",origin,browserContextId});
      await check.getByRole("button",{name:"Test camera",exact:true}).click();
      await page.waitForFunction(()=>document.querySelector("video[aria-label='Local camera preview']")?.videoWidth>0);
      await check.getByLabel("Camera input").selectOption({index:1});
      await check.getByRole("button",{name:"Test microphone",exact:true}).click();
      await check.getByLabel("Microphone input").selectOption({index:1});
      await page.waitForFunction(()=>document.querySelector("meter")?.value>0);
      await check.getByRole("button",{name:"Test speakers"}).click();
      await check.getByRole("button",{name:"Playing tone"}).waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    }
    assert.equal(admissions.has(role),false);
    assert.equal(await page.evaluate(()=>window.__classroomConnections),0);
    await check.getByRole("button",{name:"Enter Classroom"}).click();
    try{await page.getByRole("button",{name:"Leave classroom"}).waitFor({timeout:25000});}
    catch(err){console.log("connection states",await page.evaluate(()=>window.__classroomPeers.map(p=>p.states)));
      console.log("classroom feedback",await page.locator('section[aria-label="Trial classroom"]').innerText());throw err;}
    console.log(role,"joined");
    if(scenario!=="audio-cancel"){await page.getByRole("button",{name:"Camera",exact:true}).click();
    try{await page.locator('button[aria-pressed="true"]').filter({hasText:"Camera"}).waitFor({timeout:10000});}
    catch(e){console.log("camera feedback",await page.locator('section[aria-label="Trial classroom"]').innerText());
      console.log("media states",await page.evaluate(()=>window.__classroomPeers.map(p=>p.states)));throw e;}}
    await page.getByRole("button",{name:"Microphone",exact:true}).click();
    await page.locator('button[aria-pressed="true"]').filter({hasText:"Microphone"}).waitFor({timeout:10000});
    return page;
  }
  if(["insights-example","insights-rich","insights-reviewed","insights-corrected","historical-materials"].includes(scenario)){
    for(const role of ["instructor","student"])await enter(role);
    assert.notEqual(identities.get("student"),identities.get("instructor"));
    console.log(width,"both roles verified the authorized read-only archive:",scenario);
  }else if(scenario==="saved-zones"){
    for(const role of ["instructor","student"])await enter(role);
    console.log(width,"participant timezones and cross-date lesson verified");
  }else if(["archived-materials","read-materials","cancelled-history"].includes(scenario)){
    const values=[];
    for(const role of ["instructor","student"]){
      const p=await enter(role);
      values.push(await p.evaluate(async()=>{
        const a=document.querySelector("a[download$='.txt']");return (await fetch(a.href)).text();
      }));
    }
    assert.ok(values[0].length>0);assert.equal(values[0],values[1]);
    console.log(width,scenario,"read-only archive and identical notes verified for both roles");
  }else{
  const qa=scenario.startsWith("review-clock"),learnerFirst=qa&&width<500;
  const entryStarted=performance.now();
  const first=await enter(learnerFirst?"student":"instructor");
  if(qa){
    await first.getByText("Waiting for both participants. The 30-minute QA timer has not started.").waitFor();
    assert.equal(await first.getByText(/^QA lesson: .*elapsed/).count(),0);
  }
  const second=await enter(learnerFirst?"instructor":"student");
  const [t,l]=learnerFirst?[second,first]:[first,second];
  assert.notEqual(identities.get("student"),identities.get("instructor"));
  const claims=role=>JSON.parse(Buffer.from(admissions.get(role).token.split(".")[1],"base64url"));
  assert.equal(claims("student").video.room,claims("instructor").video.room);
  assert.notEqual(claims("student").sub,claims("instructor").sub);
  for(const p of [t,l]){
    try{await p.waitForFunction((audioOnly)=>{const f=document.querySelectorAll('section[aria-label="Trial classroom"] figure')[1];
      const v=f?.querySelector("video"),a=f?.querySelector("audio");
      return (audioOnly||(v?.videoWidth>0 && v.currentTime>0.1)) && a?.currentTime>0.1;},scenario==="audio-cancel",{timeout:18000});}
    catch(e){for(const who of [t,l]){console.log("classroom",await who.locator('section[aria-label="Trial classroom"]').innerText());console.log("media elements",await who.locator("figure").evaluateAll(fs=>fs.map(f=>[...f.querySelectorAll("video,audio")].map(x=>[x.tagName,x.readyState,x.currentTime,x.paused]))));
      console.log("rtp",await who.evaluate(async()=>Promise.all(window.__classroomPeers.map(async pc=>[...(await pc.getStats()).values()].filter(s=>["inbound-rtp","outbound-rtp"].includes(s.type)).map(s=>[s.type,s.kind,s.framesDecoded??s.framesEncoded,s.bytesReceived??s.bytesSent])))));}throw e;}
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
  console.log(width,scenario,"both participants receiving media; layout within viewport");
  if(scenario==="display"||scenario==="display-baseline"){
    console.log("Two sequential sign-ins and classroom entries (ms)",Math.round(performance.now()-entryStarted));
    await (await import("./verify-display.mjs")).verifyDisplay(t,l,width,scenario==="display-baseline");
  }else if(scenario==="reaction-delivery"){
    await (await import("./verify-reaction-delivery.mjs")).verifyDelivery(t,l,width);
  }else if(scenario==="grammar-choices"){
    await (await import("./verify-grammar-choices.mjs")).verifyGrammarChoices(t,l,width);
  }else if(scenario==="activities"){
    await (await import("./verify-classroom-activities.mjs")).verifyActivities(t,l,width);
  }else if(scenario==="interactions"){
    await (await import("./verify-interactions.mjs")).verifyInteractions(t,l,width);
  }else if(scenario==="media-chat"){
    await (await import("./verify-media-chat.mjs")).verifyMediaChat(t,l,width);
  }else if(scenario==="learner-text"){
    await (await import("./verify-learner-ink.mjs")).verifyLearnerText(t,l);
  }else if(scenario==="learner-ink"){
    await (await import("./verify-learner-ink.mjs")).verifyLearnerInk(t,l);
  }else if(scenario==="save-recovery"){
    await (await import("./verify-save-recovery.mjs")).verifySaveRecovery(t,l);
    await (await import("./verify-sync-restart.mjs")).verifySyncRestart(t,l);
  }else if(scenario==="page-latency"||scenario==="screen-share"){
    const {measureSwitches}=await import("./verify-page-latency.mjs");await measureSwitches(t,l);
    if(scenario==="screen-share")await (await import("./verify-screen-share.mjs")).verifyScreenShare(t,l,width);
  }else if(scenario==="blank-background"){
    await (await import("./verify-pages.mjs")).verifyBlankBackground(t,l,width);
  }else if(scenario==="pages"){
    const {verifyPages}=await import("./verify-pages.mjs");await verifyPages(t,l,width);
  }else if(scenario==="normal-reminders"){
    const server=async p=>(await(await p.waitForResponse(r=>r.ok()&&new URL(r.url()).pathname.endsWith("/renew/"))).json()).data;
    let start;
    for(const p of [t,l]){
      const data=await server(p);assert.ok(data.qa_started_at);start??=data.qa_started_at;assert.equal(data.qa_started_at,start);
      assert.equal(Date.parse(data.end)-Date.parse(start),1800000);
      assert.ok(Date.parse(data.end)-Date.parse(data.now)>28*60000);
      assert.equal(await p.getByText(/Your QA lesson ends in/).count(),0);
    }
    await l.reload();await l.getByRole("button",{name:"Enter Classroom",exact:true}).click();assert.equal((await server(l)).qa_started_at,start);
    for(const [text,wait] of [[/Your lesson ends in 10 minutes or less/,21*60000],[/Your QA lesson ends in five minutes or less/,6*60000],[/Your QA lesson ends in one minute or less/,5*60000]]){
      for(const p of [t,l])await p.getByRole("status").filter({hasText:text}).waitFor({timeout:wait});
      console.log("Both roles saw",String(text),"on the unchanged normal clock");
    }
    for(const p of [t,l])await p.getByRole("button",{name:"Leave classroom"}).waitFor({state:"hidden",timeout:75000});
  }else if(scenario==="studio"){
    const {verifyStudio}=await import("./verify-studio.mjs");await verifyStudio(t,l,width);
  }else if(scenario.startsWith("extension-")){
    const {verifyExtension}=await import("./verify-extension.mjs");
    await verifyExtension(t,l,scenario.slice("extension-".length));
    console.log(width,scenario,"both authenticated participants passed");
  }else if(scenario==="owner-check"){
    const opening=[];
    for(const p of [t,l]){
      await p.getByText(/^QA lesson: .*elapsed/).waitFor();
      opening.push(await p.locator("figure").nth(1).locator("audio").evaluate(a=>a.currentTime));
    }
    for(const [i,p] of [t,l].entries()){
      await p.waitForFunction(at=>{
        const f=document.querySelectorAll("figure")[1];return f?.querySelector("audio")?.currentTime>at+30&&f?.querySelector("video")?.videoWidth>0;
      },opening[i],{timeout:50000});
      await p.getByRole("button",{name:"Leave classroom"}).waitFor();
    }
    for(const p of [l,t])await p.getByRole("button",{name:"Leave classroom"}).click();
    console.log("Verified two distinct accounts, one room, two media identities, advancing two-way media over 30 seconds.");
  }else if(scenario==="permissions"){
    await (await import("./verify-permissions.mjs")).verifyPermissions(t,l,width);
  }else if(scenario==="dashboard-end"){
    const lists=[];
    const example="Material saved before the lesson ended.";
    await t.getByRole("textbox",{name:"Shared lesson notes"}).fill(example);
    await l.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:example}).waitFor();
    await (await import("./verify-screen-share.mjs")).presentUntilClosure(t,l);
    for(const [p,role] of [[t,"instructor"],[l,"student"]]){
      const list=await p.context().newPage();
      const path=new URL(p.url()).pathname.split("/").slice(0,-2).join("/");
      await list.goto(origin+path);
      await list.getByRole("button",{name:"In progress",exact:true}).click();
      const card=list.getByRole("article").filter({has:list.locator('a[href="'+path+'/'+id+'"]')});
      await card.getByRole("link",{name:"Rejoin Classroom"}).waitFor();
      await card.getByText(/Classroom time remaining/).waitFor();
      lists.push({list,path,card,role});
    }
    for(const {list,path,card,role} of lists){
      await card.waitFor({state:"detached",timeout:480000});
      await list.getByRole("button",{name:"Past",exact:true}).click();
      const history=list.getByRole("article").filter({has:list.locator('a[href="'+path+'/'+id+'"]')});
      await history.getByText(/confirmed.*Lesson ended/).waitFor();
      assert.equal(await history.getByRole("link",{name:/join classroom/i}).count(),0);
      await history.getByRole("link",{name:"Lesson details"}).waitFor();
      await history.getByRole("link",{name:"Saved materials",exact:true}).click();
      await list.getByText(example,{exact:true}).waitFor();
      assert.equal(await list.locator("video,[contenteditable=true]").count(),0);
      await list.getByRole("link",{name:"Back to lesson details"}).click();
      await list.getByRole("link",{name:role==="instructor"?"View saved materials":"Lesson materials",exact:true}).waitFor();
      assert.equal(await list.getByRole("link",{name:/join classroom/i}).count(),0);
    }
    console.log(width,"real scheduled classroom expired into Past, retained Confirmed status and materials for both roles");
    await (await import("./verify-screen-share.mjs")).checkClosed(t,l);
    assert.equal(renewedLogin.size,2,"both active logins renewed during the normal lesson");
  }else if(scenario==="materials-recovery"||scenario==="materials-cancel"){
    const {verifyRecovery}=await import("./verify-materials.mjs");await verifyRecovery(t,l,width,scenario==="materials-cancel");
  }else if(scenario==="presence"){
    const {verifyPresence}=await import("./verify-presence.mjs");await verifyPresence(t,l,width);
  }else if(scenario==="review-tools"||scenario==="page-tools"){
    if(scenario==="page-tools"){
      await t.getByRole("button",{name:"Teaching pages",exact:true}).click();
      await t.getByRole("button",{name:"Add page",exact:true}).click();
      for(const p of [t,l])await p.getByRole("heading",{name:"Page 2",exact:true}).waitFor();
    }
    const {verifyEditingTools}=await import("./verify-editing-tools.mjs");
    await verifyEditingTools(t,l);
  }else if(scenario==="review-reconnect"){
    const began=admissions.get("student").qa_started_at;
    assert.ok(began);
    const notes=l.getByRole("textbox",{name:"Shared lesson notes"});
    const marker="Before reconnect "+Date.now();
    await notes.click();await l.keyboard.press("Control+End");await l.keyboard.insertText(marker);
    await t.getByRole("textbox",{name:"Shared lesson notes"}).filter({hasText:marker}).waitFor();
    await l.getByText("All changes saved.",{exact:true}).waitFor();
    const prior=await l.evaluate(()=>{const n=window.__classroomConnections;window.__classroomSignal.close(4000);return n;});
    await l.waitForFunction(n=>window.__classroomConnections>n,prior,{timeout:25000});
    await l.getByText("Connected",{exact:true}).waitFor();
    await l.getByText(/^QA lesson: .*elapsed/).waitFor();
    await notes.filter({hasText:marker}).waitFor();
    await l.getByRole("button",{name:"Leave classroom"}).click();
    await l.getByRole("button",{name:"Enter Classroom"}).click();
    await notes.filter({hasText:marker}).waitFor();
    assert.equal(admissions.get("student").qa_started_at,began);
    console.log(width,"LiveKit signaling reconnect and new admission preserved notes and original QA timer");
  }else if(scenario==="canvas"||qa){
    if(qa){
      for(const p of [t,l])await p.getByText(/^QA lesson: .*elapsed/).waitFor();
      const remaining=async p=>{const m=(await p.getByText(/^QA lesson: .*elapsed/).innerText()).match(/(\d+):(\d+) remaining/);return Number(m[1])*60+Number(m[2]);};
      assert.ok(Math.abs(await remaining(t)-await remaining(l))<=2);
    }
    const {verifyCanvas}=await import("./verify-canvas.mjs");await verifyCanvas(t,l,width);
    if(qa){
      const original=admissions.get("student").qa_started_at;assert.ok(original);
      assert.equal(admissions.get("instructor").qa_started_at,original);
      await l.getByRole("button",{name:"Leave classroom"}).click();await l.getByRole("button",{name:"Enter Classroom"}).click();
      await l.getByText(/^QA lesson: .*elapsed/).waitFor();assert.equal(admissions.get("student").qa_started_at,original);
      console.log(width,"both clocks agree; reload and leave/rejoin retained the server start");
      if(scenario==="review-clock-full"){
        for(const [warning,limit] of [["five",26*60000],["one",5*60000]]){
          for(const p of [t,l])await p.getByText("Your QA lesson ends in "+warning+" minute"+(warning==="one"?"":"s")+" or less.",{exact:true}).waitFor({timeout:limit});
          console.log(width,"both participants saw "+warning+"-minute QA warning");
        }
        for(const p of [t,l]){
          await p.getByRole("button",{name:"Leave classroom"}).waitFor({state:"hidden",timeout:75000});
          await p.reload();await p.getByText("This lesson has ended. New classroom entry is closed.").waitFor();
          assert.equal(await p.getByRole("button",{name:"Enter Classroom"}).count(),0);
        }
        console.log(width,"QA hard stop and no re-entry passed");
      }
    }
  }else if(scenario==="end"){
    for(const p of [t,l])await p.getByText("Your scheduled lesson ends in five minutes or less.",{exact:true}).waitFor();
    for(const p of [t,l])await p.getByText(/One minute or less remains/).waitFor({timeout:90000});
    for(const p of [t,l])await p.getByText(/Scheduled lesson time has ended/).waitFor({timeout:130000});
    const firstGrant=admissions.get("student");
    await l.waitForTimeout(Math.max(0,Date.parse(firstGrant.access_end)-Date.now()-45000));
    for(const p of [t,l]){
      await p.getByText("Connected",{exact:true}).waitFor();
      assert.equal(await p.locator("figure").nth(1).locator("audio").evaluate(a=>!a.paused&&a.currentTime>1),true);
    }
    for(const p of [t,l]){
      await p.getByText("Classroom access has ended for this lesson.",{exact:true}).waitFor({timeout:55000});
      assert.equal(await p.getByRole("button",{name:"Enter Classroom"}).count(),0);
    }
    console.log(width,"both sessions survived login renewal, scheduled end, and closed with expiry guidance");
  }else{
  if(scenario==="recovery"){
    // Drop only the authenticated signaling connection; SFU and application stay online.
    const n=await l.evaluate(()=>{window.__classroomSignal.close(4000);return window.__classroomConnections;});
    await l.waitForFunction(count=>window.__classroomConnections>count,n,{timeout:22000});
    await l.getByText("Connected",{exact:true}).waitFor();
    await l.getByRole("button",{name:"Camera",exact:true}).click();
    const cdp=await l.context().newCDPSession(l);
    await cdp.send("Browser.setPermission",{permission:{name:"camera"},setting:"denied",origin,
      browserContextId:(await cdp.send("Target.getTargetInfo")).targetInfo.browserContextId});
    await l.getByRole("button",{name:"Camera",exact:true}).click();
    await l.getByText("That device isn't available. Check browser permissions or choose another device.").waitFor();
    await l.getByText("Connected",{exact:true}).waitFor();
    console.log("reauthorized after signaling interruption; denied camera did not end the call");
  }
  await l.getByRole("button",{name:"Leave classroom"}).click();
  await l.getByRole("button",{name:"Enter Classroom"}).click();
  await l.getByRole("button",{name:"Leave classroom"}).waitFor();
  if(scenario==="move"){
    await (await import("./verify-screen-share.mjs")).presentUntilClosure(t,l);
    const teacherPanel=await t.context().newPage(), learnerPanel=await l.context().newPage();
    await teacherPanel.goto(t.url().replace(/\/classroom$/,""));await teacherPanel.getByRole("button",{name:"Propose a new time"}).click();
    const form=teacherPanel.getByRole("dialog");
    await form.getByLabel("Week",{exact:true}).selectOption("2");
    const slot=form.getByLabel("Available time");
    await slot.locator("option").nth(1).waitFor({state:"attached"});
    await slot.selectOption({index:1});await form.getByRole("textbox").fill("Local classroom time-change test");
    await form.getByRole("button",{name:"Send proposal"}).click();
    await teacherPanel.getByText("Your proposal has been sent.").waitFor();
    await learnerPanel.goto(l.url().replace(/\/classroom$/,""));await learnerPanel.getByRole("button",{name:"Accept new time"}).click();
    await learnerPanel.getByText("The new lesson time is confirmed.").waitFor();
  }else{const teacherPanel=await t.context().newPage();await teacherPanel.goto(t.url().replace(/\/classroom$/,""));
  await teacherPanel.getByRole("button",{name:"Cancel lesson",exact:true}).click();
  const dialog=teacherPanel.getByRole("dialog");
  await dialog.getByRole("textbox").fill("Disposable local classroom test");
  await dialog.getByRole("checkbox").check();await dialog.getByRole("button",{name:"Confirm cancellation"}).click();}
  await l.getByRole("button",{name:"Leave classroom"}).waitFor({state:"hidden",timeout:15000});
  await t.getByRole("button",{name:"Leave classroom"}).waitFor({state:"hidden",timeout:15000});
  if(scenario==="move")await (await import("./verify-screen-share.mjs")).checkClosed(t,l);
  const old=admissions.get("student");
  assert.ok(old&&JSON.parse(Buffer.from(old.token.split(".")[1],"base64url")).exp>Date.now()/1000,"test a still-current participant grant");
  await l.addScriptTag({path:fileURLToPath(new URL("../node_modules/livekit-client/dist/livekit-client.umd.js",import.meta.url))});
  assert.equal(await l.evaluate(async g=>{
    const room=new window.LivekitClient.Room();try{await room.connect(g.signal_url,g.token);return true;}
    catch{return false;}finally{await room.disconnect();}
  },old),false,"revoked participant cannot reconnect");
  assert.equal((await l.request.get("http://localhost:7890/ready")).status(),204,"denial while the media service remains healthy");
  await l.goto(l.url().replace(/\/classroom$/,""));await (scenario==="move"?l.getByText("Originally confirmed",{exact:true}):l.getByText("Teacher Demo cancelled your trial lesson.")).waitFor();
  assert.equal(await l.getByRole("link",{name:"Join Classroom"}).count(),0);
  console.log(width,scenario==="move"?"accepted move":"active cancellation","removed participants and denied old entry");
  }
  }
}finally{console.log("Browser diagnostics (counts, no payloads):",Object.fromEntries(diagnostics));for(const browser of browsers)await browser.close();await rm(video);await rm(dir,{recursive:true});}
