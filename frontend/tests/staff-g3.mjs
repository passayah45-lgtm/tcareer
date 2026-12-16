import {chromium} from "playwright";
import {readFile, mkdir} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";

const origin = "http://127.0.0.1:3578";
const stage = process.argv[2];
const folder = "D:/T-Career-Development/g3-staff-1213/screens";
assert(process.env.TCAREER_EVIDENCE_DIR && ["before","after","workflow"].includes(stage));
await mkdir(folder,{recursive:true});
const browser = await chromium.launch({channel:"chrome"});
const button = (p,name)=>p.getByRole("button",{name,exact:true});
async function login(role,path="/platform/staff") {
  const p = await browser.newPage({viewport:{width:1280,height:960}});
  const pass = await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","g3_staff_1213",role+".txt"),"ascii");
  await p.goto(origin+"/login?next="+encodeURIComponent(path));
  await p.locator("input[type=email]").fill(role+"@g3.example.test");
  await p.locator("input[name=password]").fill(pass.trim());
  await button(p,"Sign in").click();
  await p.waitForURL(origin+path,{timeout:15000});
  if (path==="/platform/staff") await button(p,"Appointments").first().waitFor();
  return p;
}
async function capture(p,label) {
  for(const width of [1280,820,390]){
    await p.setViewportSize({width,height:960});
    for(const theme of ["light","dark"]){
      await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
      await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
      await p.evaluate(()=>document.fonts.ready);
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),label+" overflow "+width);
      await p.screenshot({path:join(folder,[stage,label,width,theme].join("-")+".png"),fullPage:true});
    }
  }
  await p.setViewportSize({width:1280,height:960});
  console.log(stage,label,"six layouts");
}
try {
  const p=await login("requester");
  await capture(p,"overview");
  await button(p,"Appointments").first().click();
  await p.getByText("Jordan Bell",{exact:true}).first().waitFor();
  await capture(p,"appointments");
  if(stage==="after"){
    await button(p,"Departments").first().click();
    await p.getByText(/Jordan Bell/).first().waitFor();
    await capture(p,"leadership");
    const lead=await login("director");
    assert.equal(await button(lead,"Identity checks").count(),0);
    await button(lead,"Staff directory").click();
    await lead.getByText("Nina Park",{exact:true}).first().waitFor();
    await capture(lead,"scoped-directory");
  }
  if(stage==="workflow"){
    await p.getByRole("searchbox",{name:/Account email/}).fill("qa@g3.example.test");
    await button(p,"Find account").click();
    await p.getByRole("button",{name:/Taylor Dean/}).click();
    await p.getByRole("combobox",{name:"Role",exact:true}).selectOption("academic_author");
    await p.getByRole("combobox",{name:/English pathway/}).selectOption("general");
    await button(p,"Review appointment").click();
    const reason=p.locator("textarea[name=reason]");
    assert(await reason.evaluate(el=>el===document.activeElement&&el.getAttribute("aria-invalid")==="true"));
    await reason.fill("Synthetic G3 teaching materials assignment");
    await button(p,"Review appointment").click();
    await button(p,"Submit proposal").click();
    await p.getByText(/Proposal submitted/).waitFor();
    await button(p,"Approvals").click();
    await button(p,"Withdraw request").waitFor();
    assert.equal(await button(p,"Approve").count(),0);
    console.log("Requester submitted but cannot approve");
    const second=await login("approver");
    await button(second,"Approvals").click();
    await button(second,"Approve").click();
    await capture(second,"decision");
    await second.getByLabel("Decision reason").fill("Checked academic scope independently");
    await button(second,"Confirm: Approve").click();
    await second.getByText("No requests awaiting a decision.").waitFor();
    console.log("Separate approval confirmed");
    const recipient=await login("qa","/staff/invitations");
    await button(recipient,"Review invitation").click();
    await button(recipient,"Accept appointment").click();
    await recipient.getByText(/Appointment accepted/).waitFor();
    await recipient.waitForURL(origin+"/language-learning/academic");
    await recipient.getByRole("heading",{name:/Academic publishing/i}).first().waitFor();
    await button(recipient,"New material").waitFor();
    console.log("Recipient accepted in independent context and opened publishing");
    await button(p,"Appointments").first().click();
    const active=p.locator("article").filter({hasText:"Taylor Dean"}).filter({hasText:/Active/});
    const article=active.first();
    await article.waitFor();
    const total=await active.count();
    const revoked=p.locator("article").filter({hasText:"Taylor Dean"}).filter({hasText:/Revoked/});
    const previous=await revoked.count();
    await article.getByText("Manage appointment").click();
    await article.getByLabel("Staff action").selectOption("offboard");
    await article.getByLabel("Business reason").fill("End of synthetic walkthrough");
    await button(article,"Confirm departure").click();
    await article.waitFor({state:"detached"});
    assert.equal(await revoked.count(),previous+total);
    await recipient.reload();
    await recipient.waitForFunction(()=>!document.body.innerText.includes("Academic publishing"));
    await recipient.waitForLoadState("networkidle");
    await recipient.getByRole("heading",{name:"Workspace access"}).waitFor();
    assert.equal(await recipient.getByRole("heading",{name:/Academic publishing/i}).count(),0);
    console.log("Offboarding removed staff workspace in existing browser session");
  }
} finally {
  await browser.close();
}
