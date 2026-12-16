import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium} from "playwright";

const origin = new URL(process.env.TCAREER_TEST_API);
assert.ok(["localhost", "127.0.0.1"].includes(origin.hostname));
const info = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({channel: process.env.TCAREER_QA_BROWSER === "msedge" ? "msedge" : "chrome"});
try {
  const page = await browser.newPage();
  await page.route(u => u.origin !== origin.origin, route => route.abort());
  await page.goto(new URL(info.salary, origin).href);
  async function check(actor, path, status=200, body) {
    const response = await page.evaluate(async ({path, token, body}) => {
      const headers = {"Content-Type":"application/json"};
      if (token) headers.Authorization = "Bearer " + token;
      const r = await fetch(path, {method:body ? "POST":"GET", headers, body:JSON.stringify(body),credentials:"omit"});
      return {status:r.status, data:(await r.json()).data};
    }, {path, token:info.tokens[actor], body});
    assert.equal(response.status, status, actor + " " + path);
    return response.data;
  }
  const jobs = await check("anonymous", info.salary);
  assert.equal(jobs[0].salary_min, null);
  assert.equal((await check("recruiter", info.employer))[0].salary_min, 20);
  await check("recruiter", info.settings);
  await check("viewer", info.settings, 403);
  await check("foreign", info.settings, 403);
  await check("foreign", info.dashboard, 403);
  const summary = await check("viewer", info.dashboard);
  assert.deepEqual(summary.recent_imports, []);
  assert.deepEqual(summary.recent_audit_activity.find(r => r.action === "example").metadata, {severity:"warning"});
  assert.equal((await check("manager", info.dashboard)).recent_imports[0].id, info.imported);
  await check("recruiter", info.assign, 403, {hiring_manager:info.foreign});
  await check("recruiter", info.interviews, 403, {application_id:info.application, interview_type:"online",
    scheduled_start:info.start, participant_ids:[info.foreign]});
  assert.equal((await check("recruiter", info.archive, 200, {application_ids:[info.application]}))[0].candidate_email, "");
  assert.equal((await check("learner", info.discussion))[0].body, "Example");
  await check("foreign", info.discussion, 404);
  await check("learner", info.workload, 403);
  assert.deepEqual((await check("instructor", info.workload)).workload.map(r=>r.assigned_to__email), [info.email]);
  assert.deepEqual((await check("reviewer", "/api/v1/courses/reviewer/queue/")).map(r=>r.subject), ["English"]);
  await page.context().addCookies([{name:info.cookie, value:info.session, url:origin.href, httpOnly:true}]);
  for (const [path, status] of [[info.ordinary,200],[info.protected,403]]) {
    const response = await page.goto(new URL(path, origin).href);
    assert.equal(new URL(response.url()).pathname, path);
    assert.equal(response.status(), status);
  }
} finally {
  await browser.close();
}
