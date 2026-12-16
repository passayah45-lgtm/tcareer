import assert from "node:assert/strict";
import {readFile,mkdtemp,writeFile,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {chromium} from "playwright";

const [pair,id,mode]=process.argv.slice(2);
assert.match(pair,/^qa-[a-z0-9]+$/);assert.match(id,/^[a-f0-9-]{36}$/);
const origin="http://localhost:3457";
const temp=await mkdtemp(join(tmpdir(),"tcareer-device-review-")),fixture=join(temp,"preview.y4m");
await writeFile(fixture,Buffer.concat([Buffer.from("YUV4MPEG2 W320 H240 F15:1 Ip A1:1 C420jpeg\n"),...Array.from({length:30},(_,i)=>Buffer.concat([Buffer.from("FRAME\n"),Buffer.alloc(320*240,i*6+16),Buffer.alloc(320*240/2,128)]))]));
try{
  for(const width of [1280,390])for(const role of ["instructor","student"]){
    const teacher=role==="instructor",base=teacher?"/instructor/language-teaching/lessons":"/language-learning/lessons";
    const browser=await chromium.launch({channel:"chrome",args:["--use-fake-device-for-media-stream","--use-file-for-fake-video-capture="+fixture,"--autoplay-policy=no-user-gesture-required"]});
    const ctx=await browser.newContext({permissions:["camera","microphone","clipboard-write"],viewport:{width,height:850},hasTouch:width===390,isMobile:width===390});
    const page=await ctx.newPage();
    await page.addInitScript(()=>{
      const gum=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia=async c=>{try{return await gum(c);}catch(e){(window.mediaErrors??=[]).push(e.name);throw e;}};
    });
    try{
      const admissions=[];
      page.on("request",r=>{if(r.method()==="POST"&&r.url().includes("/classroom/"))admissions.push(1);});
      const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json"),"utf8"));
      const detail=origin+base+"/"+id;
      await page.goto(origin+"/login?next="+encodeURIComponent(base+"/"+id));
      await page.locator("[name=email]").fill(creds.email);await page.locator("[name=password]").fill(creds.password);
      await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(detail);
      await page.getByText("This lesson has ended. New classroom entry is closed.").waitFor();
      const editor=page.locator("#private-notes textarea");
      if(teacher){
        await editor.waitFor();
        if(mode==="before"){
          assert.equal(await editor.isEditable(),false);
          assert.equal(await page.getByRole("button",{name:"Save private notes"}).count(),0);
          console.log("Reproduced: assigned teacher can load the ended lesson, but editor is read-only and Save absent.");break;
        }
        assert.ok(await editor.isEditable());
        // Only the disposable test pair may write. Never change owner review notes.
        if(pair==="qa-endprepcheckb"||/^qa-endsuite[0-9a-f]{8}$/.test(pair)){
          const title="Warm-up "+width, extra="\n\nDiscuss the example.\nFollow-up: "+Date.now();
          const sample=title+extra;
          await editor.fill("");await editor.pressSequentially(title);
          await page.evaluate(text=>navigator.clipboard.writeText(text),extra);
          await editor.press("Control+v");assert.equal(await editor.inputValue(),sample);
          await page.getByRole("button",{name:"Save private notes"}).click();
          await page.getByText("Notes saved privately.",{exact:true}).waitFor();await page.reload();
          await editor.waitFor();assert.equal(await editor.inputValue(),sample);
        }
      }else assert.equal(await editor.count(),0);
      await page.goto(detail+"/classroom");await page.getByRole("region",{name:"Local device check"}).waitFor();
      assert.equal(await page.getByRole("button",{name:"Enter Classroom"}).count(),0);
      await page.goto(origin+base);
      await page.getByRole("link",{name:teacher?"Lesson preparation":"Check my devices",exact:true}).click();
      if(teacher){
        for(const name of ["In progress","Ended","Cancelled","Upcoming"]){
          await page.getByRole("button",{name,exact:true}).click();
          if(name==="Ended")await page.locator('a[href*="'+id+'#private-notes"]').first().waitFor();
        }
      }
      const cdp=await ctx.newCDPSession(page);
      const browserContextId=(await cdp.send("Target.getTargetInfo")).targetInfo.browserContextId;
      const permission=(name,setting)=>cdp.send("Browser.setPermission",{permission:{name},setting,origin,browserContextId});
      await permission("camera","denied");
      await page.getByRole("button",{name:"Test camera"}).click();await page.getByRole("alert").filter({hasText:"permissions"}).waitFor();
      await permission("camera","granted");
      await page.reload();
      await page.waitForFunction(async()=>(await navigator.permissions.query({name:"camera"})).state==="granted");
      for(const [kind,label] of [["camera","Camera input"],["microphone","Microphone input"]]){
        await page.getByRole("button",{name:"Test "+kind}).click();await page.getByRole("button",{name:"Stop "+kind}).waitFor();
        await page.getByLabel(label).selectOption({index:1});
        await page.getByRole("button",{name:"Stop "+kind}).waitFor();
      }
      await page.waitForFunction(()=>document.querySelector("meter").value>0);
      await page.waitForFunction(()=>document.querySelector("video")?.videoWidth>0);
      await page.getByRole("button",{name:"Test speakers"}).click();await page.getByRole("button",{name:"Playing tone"}).waitFor();
      await page.getByRole("button",{name:"Stop device testing"}).click();
      assert.ok(await page.getByLabel("Local camera preview").evaluate(v=>v.srcObject===null));
      assert.equal(await page.locator("meter").evaluate(m=>m.value),0);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));assert.deepEqual(admissions,[]);
      console.log(role,width,"ended prejoin, privacy, local inputs, level, speaker, denial recovery, stop and layout passed");
    }catch(err){
      console.log(role,width,await page.evaluate(async()=>({
        path:location.pathname,deviceCount:(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.deviceId).length,
        permissions:await Promise.all(["camera","microphone"].map(async name=>(await navigator.permissions.query({name})).state)),
        inputs:Array.from(document.querySelectorAll("select")).map(n=>n.options.length),
        errors:window.mediaErrors,media:document.querySelector("video")?.srcObject?.getTracks().map(t=>t.readyState),
        deviceError:document.querySelector('[aria-label="Local device check"] [role=alert]')?.textContent
      })));throw err;
    }finally{await browser.close();}
  }
}finally{await unlink(fixture);await rmdir(temp);}
