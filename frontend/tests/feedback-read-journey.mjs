import assert from "node:assert/strict";
import {chromium} from "playwright";
import {localOrigin,previewOrigin} from "./local-origin.mjs";

const proxy=await localOrigin(previewOrigin("http://localhost:3467"),process.env.RECEIPT_API);
const browser=await chromium.launch({channel:"chrome"});
const dashboard="/language-learning/dashboard";
async function signIn(p){
  await p.goto(proxy.origin+"/login?next="+encodeURIComponent(dashboard));
  await p.locator("[name=email]").fill(process.env.RECEIPT_EMAIL);
  await p.locator("[name=password]").fill(process.env.RECEIPT_PASSWORD);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  await p.waitForURL(proxy.origin+dashboard);
}
async function counts(p,expected){
  const nav=p.getByRole("navigation",{name:"Homework and feedback"});
  await nav.waitFor();
  assert.equal(await nav.getByRole("link").count(),2);
  const card=nav.getByRole("link",{name:/Lesson Feedback/});
  assert.deepEqual(await card.locator("dd").allTextContents(),expected);
  return card;
}
try{
  const desktop=await browser.newContext({viewport:{width:1280,height:850}});
  const p=await desktop.newPage();
  let posts=0;
  p.on("request",r=>{if(r.method()==="POST"&&r.url().endsWith("/viewed/"))posts++;});
  await signIn(p);
  await (await counts(p,["1","0"])).click();
  const article=p.getByRole("article").filter({hasText:"Browser receipt verification"});
  await article.getByText("New",{exact:true}).waitFor();
  assert.equal(posts,0);
  await p.route("**/viewed/",r=>r.abort("failed"),{times:1});
  await article.getByRole("link",{name:"Open published feedback"}).click();
  const feedback=p.locator("#feedback");
  await feedback.getByText("Browser receipt verification",{exact:true}).waitFor();
  const retry=feedback.getByRole("button",{name:"Retry",exact:true});
  await retry.waitFor();
  const page2=await p.context().newPage();
  await page2.goto(proxy.origin+dashboard);await counts(page2,["1","0"]);await page2.close();
  const acknowledged=p.waitForResponse(r=>r.ok()&&r.url().endsWith("/viewed/"));
  await retry.click();await acknowledged;
  await p.goto(proxy.origin+dashboard);
  await counts(p,["0","1"]);await p.reload();await counts(p,["0","1"]);
  await p.getByRole("button",{name:"Account and workspaces",exact:true}).filter({hasText:/^DR$/}).click();
  const logout=p.waitForResponse(r=>r.url().endsWith("/auth/logout/"));
  await p.getByRole("button",{name:"Sign out",exact:true}).click();assert.equal((await logout).status(),204);
  const mobile=await browser.newPage({viewport:{width:390,height:844}});
  await signIn(mobile);await (await counts(mobile,["0","1"])).click();
  await mobile.getByRole("article").getByText("Previous",{exact:true}).waitFor();
  assert.ok(await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
} finally {await browser.close();await proxy.close();}
