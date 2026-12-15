import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createRequire} from "node:module";
import {test} from "node:test";

const {chromium}=createRequire(import.meta.url)("playwright");
const origin="http://localhost:3442", path="/instructor/language-teaching/availability";
const privateDir=join(process.env.LOCALAPPDATA,"TCareer-Calendar-Private");
for(const [view,width] of [["desktop",1280],["mobile",390]]){
  test("Calendar owner journey: "+view,async()=>{
    const credentials=JSON.parse(await readFile(join(privateDir,"calendar-qa-"+view+".json"),"utf8"));
    assert.equal(credentials.email,"calendar-qa-"+view+"@sprint3.example.test");
    const browser=await chromium.launch({channel:"chrome"});
    try{
      const ctx=await browser.newContext({viewport:{width,height:860},isMobile:width<600,hasTouch:width<600});
      const page=await ctx.newPage();page.setDefaultTimeout(10000);
      await page.goto(origin+"/login?next="+encodeURIComponent(path));
      await page.locator('[name="email"]').fill(credentials.email);
      await page.locator('[name="password"]').fill(credentials.password);
      const login=page.waitForResponse(r=>r.url().endsWith("/api/v1/auth/login/"));
      await page.getByRole("button",{name:"Sign in",exact:true}).click();
      const response=await login;assert.equal(response.status(),200);
      await page.waitForURL(origin+path);
      const cal=origin+"/api/v1/english/teaching-calendar/";
      const headers={authorization:"Bearer "+(await response.json()).data.access};
      const base=(await (await page.request.get(cal,{headers})).json()).data;
      if(base.active||base.weekly.some(d=>d.length)||base.overrides.length){
        const reset=await page.request.put(cal,{headers,data:{...base,weekly:Array.from({length:7},()=>[]),overrides:[],
          timezone:"UTC",active:false,notice_hours:24,cutoff_hours:24,horizon_days:30,timezone_confirmed:true}});
        assert.equal(reset.status(),200);await page.reload();
      }
      const stale=await ctx.newPage();await stale.goto(origin+path);
      await stale.getByLabel("Availability enabled").waitFor();
      await page.getByText("Availability is not enabled in your saved calendar.").waitFor();
      assert.equal(await page.getByLabel(/Advance window/i).count(),0);
      assert.equal(await page.getByLabel(/cancellation|rescheduling|cutoff/i).count(),0);
      await page.getByLabel("Minimum notice (hours)").waitFor();
      const target=new Date(Date.now()+2*86400000),date=target.toISOString().slice(0,10);
      const idx=(target.getUTCDay()+6)%7,day=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][idx];
      const pick=async()=>{if(width<600)await page.getByLabel("Day to edit").selectOption(String(idx));
        else await page.getByRole("button",{name:"Edit "+day,exact:true}).click();};
      await pick();
      await page.getByRole("button",{name:"Add window",exact:true}).click();
      await page.getByLabel("Availability enabled").check();
      await page.getByLabel("Exception date",{exact:true}).fill(date);
      await page.getByRole("button",{name:"Add date",exact:true}).click();
      assert.equal(await page.getByLabel(date+" start 1",{exact:true}).inputValue(),"09:00");
      await page.getByRole("group",{name:date,exact:true}).getByRole("button",{name:"Add window"}).click();
      const teaching=page.getByRole("group",{name:"Teaching timezone",exact:true});
      const display=page.getByRole("group",{name:"Preview timezone",exact:true});
      async function country(group,name){
        const search=group.getByRole("combobox",{name:"Country",exact:true});
        await search.fill(name);
        await search.press("ArrowDown");
        await search.press("ArrowUp");
        await search.press("Enter");
        assert.equal(await search.inputValue(),name);
        return group.getByLabel("City or timezone",{exact:true});
      }
      assert.equal(await teaching.getByLabel("City or timezone").inputValue(),"UTC");
      const us=await country(teaching,"United States");
      assert.ok(await us.locator("option").count()>2);
      assert.equal(await us.inputValue(),"");
      await page.getByRole("button",{name:"Save availability"}).click();
      await page.getByRole("alert").filter({hasText:"Choose a teaching timezone."}).waitFor();
      await us.selectOption("America/New_York");
      assert.equal(await (await country(teaching,"Guinea")).inputValue(),"Africa/Conakry");
      const save=page.getByRole("button",{name:"Save availability"});
      await save.click();
      const dialog=page.getByRole("dialog",{name:"Change teaching timezone?"});
      await dialog.getByRole("button",{name:"Cancel",exact:true}).click();
      assert.equal((await (await page.request.get(cal,{headers})).json()).data.timezone,"UTC");
      assert.equal(await page.locator("time").count(),0);
      await page.getByText("Unsaved changes",{exact:true}).waitFor();
      await save.click();
      const write=page.waitForRequest(r=>r.url()===cal && r.method()==="PUT");
      await dialog.getByRole("button",{name:"Confirm and save"}).click();
      const submitted=(await write).postDataJSON();
      assert.equal("horizon_days" in submitted,false);
      assert.equal("cutoff_hours" in submitted,false);
      await page.getByText("Availability saved.",{exact:true}).waitFor();
      await page.locator("time").first().waitFor();
      await page.reload();await pick();
      assert.equal(await page.getByLabel(day+" start 1",{exact:true}).inputValue(),"09:00");
      await page.getByLabel(date+" start 2",{exact:true}).waitFor();
      assert.equal(await teaching.getByLabel("City or timezone").inputValue(),"Africa/Conakry");
      assert.equal(await teaching.getByRole("combobox",{name:"Country",exact:true}).inputValue(),"Guinea");
      const instant=await page.locator("time").first().getAttribute("datetime");
      const beforePreview=(await (await page.request.get(cal,{headers})).json()).data;
      await (await country(display,"United States")).selectOption("America/New_York");
      const inNewYork=await page.locator("time").first().innerText();
      await display.getByRole("combobox",{name:"Country",exact:true}).fill("India");
      const india=display.getByRole("option",{name:"India",exact:true});
      if(width<600)await india.tap();else await india.click();
      assert.equal(await display.getByLabel("City or timezone",{exact:true}).inputValue(),"Asia/Kolkata");
      assert.notEqual(await page.locator("time").first().innerText(),inNewYork);
      assert.ok(await save.isDisabled());
      const afterPreview=(await (await page.request.get(cal,{headers})).json()).data;
      assert.ok(beforePreview.edit_token===afterPreview.edit_token && afterPreview.timezone==="Africa/Conakry");
      assert.equal(await page.locator("time").first().getAttribute("datetime"),instant);
      await page.getByLabel("Minimum notice (hours)").fill("2");
      await page.getByRole("button",{name:"Discard changes"}).click();
      await page.getByRole("dialog",{name:"Discard unsaved changes?"}).getByRole("button",{name:"Discard edits"}).click();
      await page.getByText("Saved availability restored.").waitFor();
      assert.equal(await page.getByLabel("Minimum notice (hours)").inputValue(),"24");
      await stale.getByLabel("Minimum notice (hours)").fill("3");
      const conflict=stale.waitForResponse(r=>r.url()===cal && r.request().method()==="PUT");
      await stale.getByRole("button",{name:"Save availability"}).click();
      assert.equal((await conflict).status(),409);
      await stale.getByRole("alert").filter({hasText:"Discard changes"}).waitFor();
      assert.equal(await stale.getByLabel("Minimum notice (hours)").inputValue(),"3");
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:join(privateDir,"calendar-"+view+".png"),fullPage:true});
    }finally{await browser.close();}
  });
}
