import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {chromium} from "playwright";
import {localOrigin,previewOrigin} from "./local-origin.mjs";

const {email,password}=JSON.parse(readFileSync(0,"utf8"));
assert.ok(email.endsWith("@profile.example.test"));
const proxy=await localOrigin(previewOrigin(process.env.TEST_LOCAL_ORIGIN),process.env.TCAREER_TEST_API);
const browser=await chromium.launch({channel:"chrome"});
try {
  const p=await browser.newPage({viewport:{width:1366,height:800}});
  await p.route(u=>u.origin!==proxy.origin,route=>route.abort());
  p.setDefaultTimeout(14000);
  const account=p.getByTitle("Account and workspaces",{exact:true});
  const header=p.locator("nav[aria-label='Workspace header']");
  const destination=async name=>{
    await p.waitForLoadState("networkidle");
    await account.click();
    await header.getByRole("link",{name,exact:true}).click();
  };
  await p.goto(proxy.origin+"/login");
  await p.locator("#login-email").fill(email);
  await p.locator("#login-password").fill(password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();
  await p.waitForURL("**/dashboard");
  await p.waitForLoadState("networkidle");
  await account.click();
  const role=header.getByText(/^student$/i);
  await role.waitFor();
  assert.equal(await role.innerText(),"Student");
  for(const name of ["My dashboard","My profile","My learning","Career profile","My certificates","Notification settings","Privacy settings"]){
    assert.equal(await header.getByRole("link",{name,exact:true}).count(),1);
  }
  await p.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,"profile-menu.png")});
  await header.getByRole("link",{name:"My profile",exact:true}).click();
  await p.waitForURL("**/profile");
  await p.getByRole("heading",{name:"Personal details"}).waitFor();
  assert.ok(await p.locator("#profile-image").isHidden());
  const rows=p.locator("aside li").filter({hasText:"Foundations of communication"});
  assert.equal(await rows.count(),2);
  assert.equal(await rows.locator("small").count(),2);
  const label=(name)=>p.getByLabel(name,{exact:false}).first();
  await label("First name").fill("Marie Rose");
  await label("Last name").fill("Diallo");
  await label("Phone number").fill("+224 123456789");
  await label("City").fill("Conakry");
  await label("Learning goals").fill("Prepare for interviews in English.");
  await label("Personal biography").fill("Student of international business.");
  await p.getByRole("button",{name:"Save changes"}).click();
  await p.getByText("Changes saved.").waitFor();
  await p.reload();
  await p.getByText("Marie Rose Diallo",{exact:true}).waitFor();
  assert.equal(await label("First name").inputValue(),"Marie Rose");
  assert.equal(await label("City").inputValue(),"Conakry");
  for(const width of [1366,768,390,320]){
    await p.setViewportSize({width,height:820});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await p.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,"profile-"+width+".png"),fullPage:true});
  }
  await p.setViewportSize({width:1366,height:800});
  for(const name of ["Upload photo","Replace photo"]){
    await p.getByRole("button",{name,exact:true}).waitFor();
    const request=p.waitForResponse(r=>r.url().endsWith("/auth/me/photo/") && r.request().method()==="PUT");
    await p.locator("#profile-image").setInputFiles("public/brand/tcareer.png");
    assert.equal((await request).status(),200);
    await account.locator("img").waitFor();
    await p.locator("aside img").first().waitFor();
  }
  await destination("My dashboard");
  await p.waitForURL("**/dashboard");
  await p.getByRole("link",{name:"My profile",exact:true}).locator("img").waitFor();
  await destination("My profile");
  await p.getByRole("button",{name:"Remove photo",exact:true}).click();
  await p.getByRole("button",{name:"Remove",exact:true}).click();
  await p.getByRole("button",{name:"Upload photo",exact:true}).waitFor();
  assert.equal(await account.locator("img").count(),0);
  await destination("My learning");
  await p.waitForURL("**/dashboard?view=learning");
  await destination("My certificates");
  await p.waitForURL("**/certificates");
  await destination("Career profile");
  await p.waitForURL("**/career-profile");
  await p.getByRole("heading",{name:/career profile/i}).first().waitFor();
  await p.waitForLoadState("networkidle");
  await p.goto("about:blank");
  console.log("Learner account, forms, private photograph, responsive layout and linked records passed");
} finally {
  await browser.close();
  await proxy.close();
}
