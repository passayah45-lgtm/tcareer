// Read-only personal acceptance capture: never save a draft or open a personal learner publication.
import assert from "node:assert/strict";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";
const origin=previewOrigin("http://localhost:3471"),before=process.argv[2]==="before";
const out=join(process.env.TEMP,"quick-feedback",before?"before":"after");
await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
try{
 const page=await browser.newPage(),id="268a4443-2157-5651-bca5-43ad662756d4";
 const {email,password}=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","instructor-qa-canvasowner.json")));
 const lesson="/instructor/language-teaching/lessons/"+id+"/materials";
 await page.goto(origin+"/login?next="+encodeURIComponent(lesson));
 await page.getByLabel("Email address",{exact:true}).fill(email);await page.locator("[name=password]").fill(password);
 await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(origin+lesson);
 await page.getByRole("heading",{name:"Automatic lesson report"}).waitFor();
 await page.getByText("Teacher feedback",{exact:true}).click();
 await page.getByRole("button",{name:"Add personalized feedback"}).click();
 const editor=page.locator("#feedback");
 for(const width of [1280,820,390])for(const theme of ["light","dark"]){
   await page.setViewportSize({width,height:850});await page.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
   await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   await page.evaluate(()=>document.fonts.ready);
   assert.equal(await editor.locator("textarea:visible").count(),before?4:0);
   console.log(width,theme,"visible textareas",await editor.locator("textarea:visible").count(),"editor height",Math.round((await editor.boundingBox()).height),"saved materials page height",await page.evaluate(()=>document.documentElement.scrollHeight));
   await editor.screenshot({path:join(out,"teacher-"+width+"-"+theme+".png")});
   await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:join(out,"page-"+width+"-"+theme+".png"),fullPage:true,animations:"disabled"});
 }
 if(!before){
   const guest=await browser.newPage();await guest.goto(origin+"/language-learning/teachers");await guest.getByLabel("Display currency").selectOption("GNF");
   await guest.getByText("Estimated conversion. The listed price is unchanged.").first().waitFor();
   assert.equal(await guest.getByText(/Local demonstration ·/).count(),0);
   for(const [offer,target,expected] of [["888ff289-c3e7-539f-80aa-c12e47b06b2a","GNF","Equivalent: 108000 GNF"],["7ad20022-f56b-55f5-aa33-23e5f9381eaf","USD","Equivalent: 12.00 USD"]]){
     await guest.goto(origin+"/language-learning/teachers/"+offer);
     await guest.getByLabel("Display currency").selectOption(target);
     await guest.getByText(expected,{exact:false}).first().waitFor();
     assert.equal(await guest.getByText(/Local demonstration/).count(),0);
   }
   console.log("Marketplace and both display conversion directions verified.");
 }
}finally{await browser.close();}
