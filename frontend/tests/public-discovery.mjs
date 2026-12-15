// The fault proxy is test-only. Healthy requests go to the real Django test server.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const api = new URL(process.env.TEST_DISCOVERY_API);
assert.ok(["localhost", "127.0.0.1"].includes(api.hostname));
const noCert = "No certificate was found with that number.";
const noCourse = "We couldn't find the course you're looking for.";
const certDown = "We can't verify this certificate right now. Please try again later.";
const coursesDown = "We couldn't load courses right now. Please try again.";
const empty = "No courses match your search. Try different filters.";
let fault;
const proxy = createServer(async (req, res) => {
  try {
    if (fault === "disconnect") return res.destroy();
    if (fault) {
      res.writeHead(fault.status, {"Content-Type": "application/json", "Connection": "close"});
      return res.end(fault.body);
    }
    const upstream = await fetch(api.origin + req.url, {redirect:"error"});
    res.writeHead(upstream.status, {"Content-Type":"application/json"});
    res.end(await upstream.text());
  } catch { res.destroy(); }
});
async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return server.address().port;
}
const proxyPort = await listen(proxy);
const reserve = createServer();
const port = await listen(reserve);
await new Promise(resolve => reserve.close(resolve));
const origin = "http://127.0.0.1:" + port;
const service = spawn(process.execPath, [require.resolve("next/dist/bin/next"), "start", "-H", "127.0.0.1", "-p", String(port)], {
  cwd: process.env.TCAREER_TEST_BUILD_DIR || process.cwd(),
  env: {...process.env, INTERNAL_API_URL:"http://127.0.0.1:" + proxyPort + "/api/v1"}, windowsHide:true, stdio:"ignore",
});
let browser;
try {
  for (let i=0; i<100; i++) {
    if (service.exitCode !== null) throw Error("Local Next test server exited");
    if (await fetch(origin + "/verify").then(r => r.ok).catch(() => false)) break;
    await sleep(200);
  }
  browser = await chromium.launch({channel:"chrome"});
  for (const width of [1280,390]) {
    const ctx = await browser.newContext({viewport:{width,height:844},isMobile:width===390,hasTouch:width===390});
    const page = await ctx.newPage();
    page.setDefaultTimeout(6500);
    await ctx.route("**/*", r => ["localhost","127.0.0.1"].includes(new URL(r.request().url()).hostname) ? r.continue() : r.abort());
    async function check(path, message, retry=false, base=origin) {
      await page.goto(base + path, {waitUntil:"domcontentloaded"});
      await page.getByText(message, {exact:true}).first().waitFor();
      assert.equal(await page.getByRole("link", {name:"Try again",exact:true}).count(), Number(retry));
      assert.doesNotMatch(await page.locator("body").innerText(), /private-fixture-detail|private review evidence|Certificate Invalid|Traceback|Reference:/);
    }
    // Run on this suite's real Next/Django pair, independent of the owner's DB and rate limits.
    await check("/verify/TC-QA-NOT-ISSUED", noCert);
    await check("/courses?search=no-stage4a-match", empty);
    await check("/verify/TC-QA-VALID", "Certificate Valid");
    await check("/verify/TC-QA-REVOKED", "This certificate has been revoked.");
    await check("/verify/TC-QA-ABSENT", noCert);
    await check("/tracks", "Local QA engineering track");
    await check("/tracks/local-qa-engineering", "Local QA engineering track");
    await check("/courses", "Stage Four Local QA");
    await page.getByRole("link").filter({hasText:"Stage Four Local QA"}).first().click();
    await page.getByRole("heading", {name:"Stage Four Local QA"}).waitFor();
    await check("/courses?search=unmatched-search-term", empty);
    await check("/courses/" + process.env.TEST_PRIVATE_COURSE, noCourse);
    await check("/courses/not-a-real-course", noCourse);
    for (const failure of ["disconnect", {status:503,body:'{"detail":"private-fixture-detail"}'}, {status:200,body:"not JSON"}]) {
      fault = failure;
      await check("/verify/TC-QA-VALID", certDown, true);
      await check("/tracks", "We couldn\x27t load career tracks right now.", true);
      await check("/tracks/local-qa-engineering", "We couldn\x27t load this track right now.", true);
      await check("/courses", coursesDown, true);
      await check("/courses/" + process.env.TEST_COURSE, "We couldn't load this course right now. Please try again.", true);
    }
    fault = {status:404,body:'{"success":false,"data":null,"errors":{"valid":false}}'};
    await check("/verify/TC-QA-VALID", certDown, true);
    fault = {status:200,body:'{"success":true,"data":{"outcome":"valid","valid":true,"certificate":null}}'};
    await check("/verify/TC-QA-VALID", certDown, true);
    fault = null;
    await page.getByRole("link", {name:"Try again"}).click();
    await page.getByText("Certificate Valid", {exact:true}).waitFor();
    for(const path of ["/courses?search=Stage", "/courses/"+process.env.TEST_COURSE]){
      fault={status:503,body:'{}'};
      await check(path,path.startsWith("/courses?")?coursesDown:"We couldn't load this course right now. Please try again.",true);
      fault=null;
      await page.getByRole("link",{name:"Try again",exact:true}).click();
      await page.getByRole("heading",{name:"Stage Four Local QA",exact:true}).waitFor();
      assert.equal(new URL(page.url()).pathname+new URL(page.url()).search,path);
    }
    fault={status:503,body:"{}"};
    await check("/tracks","We couldn\x27t load career tracks right now.",true);
    fault=null;
    await page.getByRole("link",{name:"Try again",exact:true}).click();
    await page.getByText("Local QA engineering track",{exact:true}).waitFor();
    fault = {status:403,body:'{"detail":"private-fixture-detail"}'};
    await check("/courses", "Access restricted. You do not have permission to access this page. Please sign in with an authorized account or contact T-Career support if you believe this is a mistake.");
    fault = null;
    await ctx.close();
    console.log(width + "px Chrome: local preview, disposable records, failures and recovery passed");
  }
} finally {
  await browser?.close();
  if (service.exitCode === null && service.signalCode === null) {
    const stopped = once(service,"exit"); service.kill(); await stopped;
  }
  proxy.closeAllConnections(); proxy.close();
}
