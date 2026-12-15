import assert from "node:assert/strict";
import {chromium} from "playwright";
import {connect} from "node:net";
import {localOrigin,previewOrigin} from "./local-origin.mjs";

const mode=process.env.TC_STAGE3_MODE;
assert.ok(["simulation","unavailable"].includes(mode));
const frontend=new URL(previewOrigin());
const proxy=await localOrigin(frontend.origin,process.env.TC_STAGE3_API,true,Number(process.env.TC_TEST_PROXY_PORT||0));
// The Next development client waits for its HMR connection before hydrating.
proxy.server.on("upgrade",(req,socket,head)=>{
  if (!req.url.startsWith("/_next/")) return socket.destroy();
  const upstream=connect(Number(frontend.port),frontend.hostname,()=>{
    upstream.write(`GET ${req.url} HTTP/1.1\r\n`+Object.entries(req.headers)
      .map(([k,v])=>`${k}: ${v}`).join("\r\n")+"\r\n\r\n");
    if(head.length) upstream.write(head);
    socket.pipe(upstream).pipe(socket);
  });
  upstream.on("error",()=>socket.destroy());
  socket.on("error",()=>upstream.destroy());
  socket.on("close",()=>upstream.destroy());
});
let browser;
try {
  browser=await chromium.launch({channel:"chrome"});
  const page=await browser.newPage({viewport:{width:mode==="unavailable"?390:1280,height:850}});
  page.setDefaultTimeout(30000);
  await page.route(url=>url.origin!==proxy.origin, r=>r.abort());
  const goto=p=>page.goto(proxy.origin+p);
  page.on("pageerror",error=>console.warn("Page exception:",error.name));
  await goto("/login?next=/ai/learning");
  const email=page.locator("#login-email");
  try { await email.waitFor(); }
  catch (error) {
    console.warn("Sign-in diagnostic:",await page.title(),(await page.locator("body").innerText()).slice(0,240));
    throw error;
  }
  await email.fill(process.env.TC_STAGE3_EMAIL);
  await page.locator("#login-password").fill(process.env.TC_STAGE3_PASSWORD);
  const availability=()=>page.waitForResponse(r=>r.url()===proxy.origin+"/api/v1/ai/learning/availability/" && r.ok());
  const tutorMode=availability();
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await page.waitForURL(url=>url.pathname==="/ai/learning");
  assert.equal((await (await tutorMode).json()).data.tutor,mode);
  const notice=mode==="unavailable"?/AI assistance is unavailable right now/:/development preview uses simulated responses/i;
  await page.getByText(notice).first().waitFor();
  assert.equal(await page.getByRole("button",{name:"Ask tutor",exact:true}).count(),mode==="simulation"?1:0);
  // A signed-out first render can also show unavailable. Wait for the authenticated result
  // before navigating away, so the test never cancels an in-flight cookie rotation.
  const planMode=availability();
  await goto("/ai/learning/plans");
  assert.equal((await (await planMode).json()).data.plans,mode);
  await page.getByText(notice).first().waitFor();
  assert.equal(await page.getByRole("button",{name:/Generate plan/i}).count(),mode==="simulation"?1:0);
  await goto("/ai/learning/history");
  await page.getByText("Saved revision question",{exact:true}).first().waitFor();
  await goto(process.env.TC_STAGE3_LESSON);
  await page.getByRole("button",{name:"Ask AI tutor"}).click();
  if(mode==="unavailable"){
    await page.getByText(notice).waitFor();
    assert.equal(await page.getByRole("button",{name:"Send",exact:true}).count(),0);
    await page.getByRole("link",{name:"Independent practice",exact:true}).last().click();
    await page.waitForURL(url=>url.pathname==="/language-learning/practice");
    await page.getByRole("heading",{name:"Independent English practice",exact:true}).waitFor();
    await page.getByText("No available practice activities match these filters.",{exact:true})
      .or(page.locator("article").filter({hasText:"Practice set"})).first().waitFor();
  }else{
    await page.getByText(/Lesson tutor · Development preview/).waitFor();
    await page.getByLabel(/Question about this lesson/).fill("Give one example.");
    await page.getByRole("button",{name:"Send",exact:true}).click();
    await page.getByText("Simulated response",{exact:true}).waitFor();
  }
}finally{await browser?.close();await proxy.close();}
