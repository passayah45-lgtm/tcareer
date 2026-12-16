// Only the detached local artifact and existing read-only QA routes. Never target a public site.
import {chromium} from "playwright";
import assert from "node:assert/strict";
import {localOrigin} from "./local-origin.mjs";
import {join} from "node:path";

const candidatePort=Number(process.env.TCAREER_RESTORED_PORT || 0);
assert(Number.isInteger(candidatePort) && candidatePort>=0 && candidatePort<65536);
const uiPort = candidatePort ? Number(process.env.TCAREER_RESTORED_UI_PORT ?? 3597) : 3593;
assert(Number.isInteger(uiPort) && uiPort >= 1024 && uiPort < 65536);
const ui = "http://127.0.0.1:" + uiPort;
const api = "http://127.0.0.1:"+(candidatePort || 8304);
const out = process.env.TCAREER_EVIDENCE_DIR;
assert.match(out, /^D:[\\/]T-Career-Development[\\/]evidence[\\/]/i);
for (const [path, code] of [[ui+"/login",200],[api+"/api/v1/notifications/",401],
                             [api+"/api/v1/english/teachers/",200]]) {
  const results = [];
  async function sample(){
    const start = performance.now();
    const response = await fetch(path, {redirect:"error",signal:AbortSignal.timeout(12000)});
    await response.arrayBuffer();
    assert.equal(response.status,code,path);
    results.push(Math.round(performance.now()-start));
  }
  await sample();
  const cold = results.pop();
  for(let run=0;run<10;run++) await Promise.all([sample(),sample()]);
  results.sort((a,b)=>a-b);
  console.log(path, {code, cold, n:results.length, median:results[9],p95:results[18],max:results[19]});
}
const proxy=await localOrigin(ui,api);
try {
  for(const channel of ["chrome","msedge"]){
    const browser=await chromium.launch({channel,headless:true});
    try {
      for(const width of [1280,820,390]){
        const page=await browser.newPage({viewport:{width,height:850},colorScheme:width===820?"dark":"light"});
        await page.route("**/*",route=>new URL(route.request().url()).origin===proxy.origin ?
          route.continue():route.abort());
        await page.goto(proxy.origin+"/login");
        const email=page.locator('input[type=email]');
        await email.fill("acceptance@example.invalid");
        await page.keyboard.press("Tab");
        assert.equal(await page.locator('a[href="/forgot-password"]').evaluate(e=>e===document.activeElement),true);
        await page.keyboard.press("Tab");
        assert.equal(await page.locator('input[type=password]').evaluate(e=>e===document.activeElement),true);
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        const teachers = page.waitForResponse(r => {
          const url = new URL(r.url());
          return url.origin === proxy.origin && url.pathname === "/api/v1/english/teachers/";
        }, {timeout:12000});
        await page.goto(proxy.origin+"/language-learning/teachers");
        assert.equal((await teachers).status(), 200);
        await page.locator("h1").first().waitFor({state:"visible", timeout:10000});
        assert.equal(await page.getByText(/couldn't reach T-Career/).count(), 0);
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        await page.screenshot({path:join(out,channel+"-"+width+".png")});
        console.log(channel,width,new URL(page.url()).pathname,"ok");
        await page.close();
      }
    } finally {await browser.close();}
  }
} finally {proxy.server.closeAllConnections();proxy.server.close();}
