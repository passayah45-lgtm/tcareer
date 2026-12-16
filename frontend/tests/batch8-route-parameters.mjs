import assert from "node:assert/strict";
import {chromium} from "playwright";
import {localOrigin, previewOrigin} from "./local-origin.mjs";

const env = process.env;
const proxy = await localOrigin(previewOrigin(), env.TC_STAGE3_API, false, Number(env.TC_TEST_PROXY_PORT || 0));
let browser;
try {
  browser = await chromium.launch({channel:"chrome"});
  const open = async () => {
    const page = await browser.newPage();
    await page.route(url => url.origin !== proxy.origin, route => route.abort());
    return page;
  };
  async function signIn(page, email, path) {
    await page.goto(proxy.origin + "/login?next=" + encodeURIComponent(path));
    await page.locator("#login-email").fill(email);
    await page.locator("#login-password").fill(env.TC_TEST_PASSWORD);
    await page.getByRole("button", {name:"Sign in", exact:true}).click();
    await page.waitForURL(proxy.origin + path);
  }
  const student = await open();
  await student.goto(proxy.origin + "/u/route-learner");
  await student.getByRole("heading", {name:"Route Test Learner", exact:true}).waitFor();
  assert.match(await student.title(), /Route Test Learner/);
  await signIn(student, env.TC_TEST_STUDENT, "/ai/interview/session/" + env.TC_TEST_SESSION);
  await student.getByRole("heading", {name:"Route test interview", exact:true}).waitFor();
  const quizCheck = student.waitForResponse(r => r.url() === proxy.origin
    + "/api/v1/assessments/" + env.TC_TEST_COURSE + "/can-attempt/" && r.ok());
  await student.goto(proxy.origin + "/quiz/" + env.TC_TEST_COURSE);
  await quizCheck;
  const teacher = await open();
  await signIn(teacher, env.TC_TEST_TEACHER, "/instructor/courses/" + env.TC_TEST_COURSE);
  await teacher.getByRole("heading", {name:"Route test course", exact:true}).waitFor();
} finally {
  await browser?.close();
  await proxy.close();
}
