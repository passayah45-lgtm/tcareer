import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3489");
const browser=await chromium.launch({channel:"chrome",args:["--use-fake-device-for-media-stream"]});
try {
 const ctx=await browser.newContext({viewport:{width:390,height:844},permissions:["microphone"]});
 const page=await ctx.newPage();
 const dest="/language-learning/practice?category=speaking";
 await page.addInitScript(()=>{
   window.testStreams=[];
   const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
   navigator.mediaDevices.getUserMedia=async constraints=>{
     const stream=await original(constraints);window.testStreams.push(stream);return stream;
   };
 });
 const u=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suiteadvancedtest.json"),"utf8"));
 assert.equal(u.email,"student-qa-suiteadvancedtest@classroom.example.test");
 await page.goto(origin+"/login?next="+encodeURIComponent(dest));
 await page.getByLabel("Email address",{exact:true}).fill(u.email);
 await page.locator("[name=password]").fill(u.password);
 await page.getByRole("button",{name:"Sign in",exact:true}).click();
 await page.locator("article").filter({hasText:"Explain a decision"}).getByRole("button").click();
 await page.getByRole("button",{name:"Prepare voice rehearsal"}).click();
 assert.equal(await page.evaluate(()=>window.testStreams.length),0);
 const transfers=[];
 page.on("request",req=>{if(!["GET","HEAD","OPTIONS"].includes(req.method())&&
   !new URL(req.url()).pathname.includes("/auth/"))transfers.push(req.url());});
 await page.getByRole("button",{name:"Start recording"}).click();
 await page.getByText("Recording 0:01",{exact:true}).waitFor();
 await page.getByRole("button",{name:"Stop recording"}).click();
 assert.match(await page.getByLabel("Review voice recording").getAttribute("src"),/^blob:/);
 assert.equal(await page.evaluate(()=>window.testStreams.every(s=>s.getTracks().every(t=>t.readyState==="ended"))),true);
 await page.getByRole("button",{name:"Discard recording"}).click();
 assert.equal(await page.getByLabel("Review voice recording").count(),0);
 assert.deepEqual(transfers,[]);
 console.log("Passed: explicit local rehearsal, synthetic mic released, blob playback available, discard, no upload.");
} finally {await browser.close()}
