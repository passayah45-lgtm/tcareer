// Read-only smoke of the two dedicated local acceptance lessons. Opening the
// learner's published report legitimately acknowledges just this QA revision.
import {chromium} from "playwright";
import assert from "node:assert/strict";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3477"),pair="qa-suitequickfeedback";
const before=process.argv[2]==="before";
const dir=join(process.env.TEMP,"quick-feedback",before?"demo-before":"demo");await mkdir(dir,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
try{
 for(const [role,id] of [["instructor","211703ed-d5f4-5cc4-934c-15f52dfcfa1d"],["student","d427f24f-dce3-5bc2-b145-a5534b617185"]]){
   const p=await browser.newPage(),path=(role==="instructor"?"/instructor/language-teaching":"/language-learning")+"/lessons/"+id+"/materials";
   const {email,password}=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json")));
   await p.goto(origin+"/login?next="+encodeURIComponent(path));
   await p.locator("[name=email]").fill(email);await p.locator("[name=password]").fill(password);
   await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+path);
   const facts=p.getByRole("region",{name:"Automatic lesson report"});
   await facts.getByText("No structured activity was recorded.").waitFor();
   await p.getByText("Teacher feedback",{exact:true}).click();
   if(role==="instructor"){
     await p.getByRole("button",{name:"Add personalized feedback"}).click();
     if(before)assert.equal(await p.locator("#feedback textarea:visible").count(),4);
     else{
       assert.equal(await p.locator("#feedback textarea").count(),0);
       assert.equal(await p.locator("#feedback select").count(),7);
     }
   }else{
     await p.locator("#feedback").getByText("intersection",{exact:true}).waitFor({state:before?"attached":"visible"});
     assert.equal(await p.getByRole("button",{name:"Save draft"}).count(),0);
     if(!before){
       await p.goto(origin+"/language-learning/dashboard");
       await p.getByRole("navigation",{name:"Homework and feedback"}).waitFor();
       await p.goto(origin+path+"#feedback");
       await p.locator("#feedback").getByText("intersection",{exact:true}).waitFor();
     }
   }
   for(const width of [1280,820,390])for(const theme of ["light","dark"]){
     await p.setViewportSize({width,height:850});await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
     await p.evaluate(t=>{document.documentElement.classList.toggle("dark",t==="dark");window.scrollTo(0,0);},theme);
     await p.evaluate(()=>document.fonts.ready);
     assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
     await p.screenshot({path:join(dir,role+"-"+width+"-"+theme+".png"),fullPage:true,animations:"disabled"});
   }
   await p.close();console.log(role,"QA lesson and six full-page captures verified");
 }
}finally{await browser.close();}
