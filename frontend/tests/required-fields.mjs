import assert from "node:assert/strict";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3505"), before=process.argv.includes("--before");
const browser=await chromium.launch({channel:"chrome"});
try {
 const page=await browser.newPage({reducedMotion:"reduce"});
 for(const route of ["register","login","forgot-password","recruit","verify"]){
  await page.goto(origin+"/"+route);
  await page.locator("form").last().waitFor();
  const form=page.locator("form").last(), fields=form.locator("input:not([type=hidden]),select,textarea");
  if(!before){
   const compulsory=fields.locator('xpath=self::*[@required or @aria-required="true"]');
   assert.ok(await compulsory.count(),route+" has no identified required field");
   for(const field of await compulsory.all())assert.ok(await field.evaluate(e=>[...e.labels].some(l=>l.querySelector(".field-mark-required"))),route+" missing marker");
   assert.ok(await form.getByText("* Required fields",{exact:true}).isVisible());
   if(route==="forgot-password"){
    await fields.first().fill("not-an-email");
    await form.locator("button[type=submit],button:not([type])").first().click();
    assert.ok(await fields.first().evaluate(e=>e===document.activeElement&&e.getAttribute("aria-invalid")==="true"
      &&(e.getAttribute("aria-describedby")||"").split(" ").some(id=>document.getElementById(id)?.textContent.trim())));
    assert.equal(await fields.first().inputValue(),"not-an-email");
    await fields.first().fill("example@example.test");assert.notEqual(await fields.first().getAttribute("aria-invalid"),"true");
    await fields.first().fill("");
   }
  }
  for(const width of [1280,820,390])for(const theme of ["light","dark"]){
   await page.setViewportSize({width,height:860});await page.emulateMedia({colorScheme:theme});
   await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),route+" overflow");
   await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,[before?"before":"after",route,width,theme].join("-")+".png"),animations:"disabled"});
  }
 }
 console.log("PASS",before?"before":"after",origin,process.env.TCAREER_EVIDENCE_DIR);
}finally{await browser.close();}
