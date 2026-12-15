import assert from "node:assert/strict";
import {chromium} from "playwright";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {localOrigin} from "./local-origin.mjs";

const mode = process.argv[2];
const folder = process.env.TCAREER_EVIDENCE_DIR;
assert(["before","after","invited"].includes(mode) && folder);
const browser = await chromium.launch({channel:"chrome"});
const proxy = mode==="invited" ? await localOrigin("http://127.0.0.1:3585",process.env.TCAREER_TEST_API) : null;
const origin = proxy?.origin ?? "http://127.0.0.1:"+(mode==="before"?3582:3584);
const errors = [];

async function login(role,path){
  const page = await browser.newPage({viewport:{width:1280,height:920}});
  if(proxy){
    page.on("response",response=>{
      const path=new URL(response.url()).pathname;
      if(path.startsWith("/api/")) console.log(response.status(),path.replace(/[a-f0-9-]{32,}/g,"id"));
    });
  }
  page.setDefaultTimeout(14000);
  page.on("pageerror",e=>errors.push(e.name));
  page.on("response",r=>{if(r.status()>=500)errors.push(new URL(r.url()).pathname)});
  const password = proxy ? process.env.TCAREER_TEST_PASSWORD : await readFile(join(
    process.env.LOCALAPPDATA,"TCareer-Classroom-Private","g5_departments_1213",role+".txt"),"ascii");
  await page.goto(origin+"/login?next="+encodeURIComponent(path));
  await page.locator("input[type=email]").fill(role+(proxy?"@inbox.example.test":"@g5.example.test"));
  await page.locator("input[name=password]").fill(password.trim());
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await page.waitForURL(url=>url.pathname===path);
  await page.waitForLoadState("networkidle");
  return page;
}

async function open(page){
  const bell = page.getByRole("button",{name:"Notifications",exact:true}).first();
  await bell.focus();
  await bell.press("Enter");
  const panel = page.getByRole("region",{name:"Notifications"});
  await panel.getByText(/^\d+ unread$/).waitFor();
  return panel;
}
async function capture(page,name){
  await page.evaluate(()=>document.fonts.ready);
  await page.screenshot({path:join(folder,name+".png")});
}
try {
  console.log("Evidence:",folder);
  if(proxy){
    const page=await login("recipient","/settings/notifications");
    const panel=await open(page);
    await panel.getByRole("combobox").selectOption("staff");
    await panel.getByText("1 unread",{exact:true}).waitFor();
    await capture(page,"eligible");
    await panel.getByRole("button",{name:/Staff appointment invitation/}).click();
    await page.waitForURL(origin+"/staff/invitations");
    await page.getByRole("button",{name:"Review invitation"}).click();
    await page.getByRole("button",{name:"Accept appointment"}).waitFor();
    await capture(page,"review");
    const accepted=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/accept/"));
    await page.getByRole("button",{name:"Accept appointment"}).click();
    assert.equal((await accepted).status(),200);
    await page.waitForURL(url=>url.pathname!=="/staff/invitations");
    await page.waitForLoadState("networkidle");
    console.log("Landing",new URL(page.url()).pathname);
    assert.equal(new URL(page.url()).pathname,"/language-learning/academic");
    await page.getByRole("heading",{name:"Academic publishing",exact:true}).waitFor();
    assert.equal(await page.getByText(/Access restricted/).count(),0);
    await capture(page,"landing");
    const after=await open(page);
    await after.getByRole("combobox").selectOption("staff");
    await after.getByText("Invitation no longer actionable").waitFor();
    assert.equal(await after.getByRole("button",{name:/Staff appointment invitation/}).count(),0);
    console.log("Invitation reviewed, accepted and retired in the same session");
  } else if (mode==="before"){
    const page=await login("director","/departments");
    await page.getByRole("button",{name:"Notifications",exact:true}).click();
    await page.getByText("Staff appointment invitation",{exact:true}).waitFor();
    await capture(page,"before");
  } else {
    for(const [who,path,view] of [
      ["director","/departments","department"],["reserved","/settings/notifications","account"],
      ["executive","/platform/dashboard","platform"],["operations","/departments","department"],
      ["dual","/departments","department"],["reviewer","/departments","department"]
    ]){
      const page=await login(who,path);
      const panel=await open(page);
      const selector=panel.getByRole("combobox");
      assert.equal(await selector.inputValue(),view);
      assert.equal(await panel.getByText("Staff appointment invitation",{exact:true}).count(),0);
      if(who==="director"){
        for(const width of [1280,820,390]){
          await page.setViewportSize({width,height:920});
          for(const theme of ["light","dark"]){
            await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
            const rect=await panel.boundingBox();
            assert(rect && rect.x>=0 && rect.x+rect.width<=width+1 && rect.y+rect.height<=921);
            await capture(page,"department-"+width+"-"+theme);
          }
        }
      }
      await selector.selectOption("all");
      await panel.getByText(/^\d+ unread$/).waitFor();
      if(who!=="executive")await panel.getByText("Invitation no longer actionable").first().waitFor();
      assert.equal(await panel.getByRole("button",{name:/Staff appointment invitation/}).count(),0);
      await capture(page,who+"-all");
      await selector.press("Escape");
      assert.equal(await panel.count(),0);
      console.log(who,view,"scoped, global, escape passed");
      await page.close();
    }
  }
  assert.deepEqual(errors,[]);
} finally {await browser.close();await proxy?.close();}
