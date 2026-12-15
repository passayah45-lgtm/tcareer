import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";
import { previewOrigin } from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3509"), browser=await chromium.launch({channel:"chrome"});
try {
 const page=await browser.newPage();
 if(process.env.TCAREER_ADMIN_PREVIEW_PORT) {
  await page.goto("http://localhost:"+Number(process.env.TCAREER_ADMIN_PREVIEW_PORT)+"/admin/login/");
  const username=page.locator("[name=username]");
  await page.locator("label[for=id_username] .tc-field-required").waitFor();
  await page.locator("input[type=submit]").click();
  assert.equal(await username.evaluate(e=>document.activeElement===e),true);
  assert.ok(await page.locator("#id_username-client-error").innerText());
  await username.fill("local-check");
  assert.equal(await page.locator("#id_username-client-error").count(),0);
  console.log("Admin: required label, inline validation, first-invalid focus and recovery passed.");
 }
 const qa=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-qa-suitecoursereadertwo.json"),"utf8"));
 assert.ok(qa.email.endsWith("@classroom.example.test"));
 await page.goto(origin+"/login?next=%2Fai%2Flearning");
 await page.locator("[name=email]").fill(qa.email);await page.locator("[name=password]").fill(qa.password);
 await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(origin+"/ai/learning");
 const mode=page.getByLabel(/Tutoring mode/),question=page.locator("textarea[placeholder='Ask the tutor...']");
 await question.fill("Draft for local field check");
 for(const value of ["explain","question"]) {
  await mode.selectOption(value);
  const required=value==="question";
  await page.getByLabel(required?"Your question":"Additional question (Optional)",{exact:true}).waitFor();
  assert.equal(await question.getAttribute("aria-required"),String(required));
  assert.equal(await question.evaluate(e=>!!e.labels[0].querySelector(".field-mark-required")),required);
  assert.equal(await question.inputValue(),"Draft for local field check");
 }
 console.log("Tutor: both directions of the mode rule passed; unsent text retained, no request to a provider.");
 await page.goto(origin+"/career-profile");
 const file=page.getByLabel(/^Upload image/),link=page.getByPlaceholder("Image or video URL");
 await link.waitFor();
 async function marked(control, expected){
  assert.equal(await control.getAttribute("aria-required"),String(expected));
  assert.equal(await control.evaluate(e=>Boolean(e.labels[0].querySelector(".field-mark-required"))),expected);
 }
 await marked(file,true);await marked(link,true);
 await link.fill("https://example.invalid/local-only.png");await marked(file,false);
 await link.fill("");await marked(file,true);
 await file.setInputFiles({name:"local-only.png",mimeType:"image/png",buffer:Buffer.from([137,80,78,71])});
 await marked(link,false);await file.setInputFiles([]);await marked(link,true);
 console.log("Career profile: file and URL alternatives verified without submitting.");
}finally{await browser.close()}
