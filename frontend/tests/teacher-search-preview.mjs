// Read-only acceptance test against the disposable Sprint 2 development preview.
import {test} from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {previewOrigin} from "./local-origin.mjs";
const require = createRequire(import.meta.url);
const {chromium} = require("playwright");

const origin = previewOrigin("http://127.0.0.1:3000");
const endpoint = previewOrigin("http://127.0.0.1:8000") + "/api/v1/english/teachers/";
const matches = url => url.split("?")[0] === endpoint;
test("Directory layout at the approved 834px reference width", async () => {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    const page = await browser.newPage({viewport:{width:834,height:941}});
    await page.goto(origin + "/language-learning/teachers");
    const card = page.getByRole("article",{name:"Maya Ellis (Demo)"});
    await card.waitFor();
    const search = await page.getByRole("button",{name:"Search teachers",exact:true}).boundingBox();
    for (const name of ["specialization","level","currency","min_price","max_price"]) {
      const field = await page.locator('[name="'+name+'"]').boundingBox();
      assert.ok(Math.abs(field.y+field.height-search.y-search.height)<3, name+" and Search should share a row");
    }
    const summary = await card.getByRole("heading",{level:2}).boundingBox();
    const trial = await card.getByText("Trial lesson",{exact:true}).boundingBox();
    const box = await card.boundingBox();
    assert.ok(box.y<500 && box.height>=180 && box.height<=280,"Card should remain in the reference's first-screen band");
    assert.ok(summary.x-box.x>=150 && trial.x>=summary.x+summary.width,"Keep portrait, identity and trial terms in order");
    await page.getByRole("button",{name:"Search the platform"}).click();
    await page.locator('input[placeholder="Search courses, tracks..."]:visible').waitFor();
  } finally { await browser.close(); }
});
for (const width of [1280, 390]) {
  test("Search teachers in live Chrome at " + width, async () => {
    const browser = await chromium.launch({channel:"chrome"});
    try {
      const page = await browser.newPage({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390});
      page.setDefaultTimeout(10000);
      await page.goto(origin + "/language-learning/teachers");
      const maya = page.getByRole("link",{name:"Maya Ellis (Demo)",exact:true});
      await maya.waitFor();
      const field = name => page.locator('[name="'+name+'"]');
      const search = page.getByRole("button",{name:"Search teachers",exact:true});
      async function submit(filters,status=200,keyboard=false) {
        const [res] = await Promise.all([
          page.waitForResponse(r=>matches(r.url()) && r.request().method()==="GET",{timeout:5000}),
          keyboard ? field("q").press("Enter") : search.click()
        ]);
        assert.equal(res.status(),status);
        assert.deepEqual(Object.fromEntries(new URL(res.url()).searchParams),{...filters,page:"1"});
        return res.json();
      }
      const filters = {q:"Maya",level:"B1",specialization:"business",currency:"USD",min_price:"0",max_price:"12"};
      const priceRange=page.getByRole("group",{name:"Trial lesson price"});
      const min=priceRange.getByRole("spinbutton",{name:"Minimum price (Optional)",exact:true});
      const max=priceRange.getByRole("spinbutton",{name:"Maximum price (Optional)",exact:true});
      const [left,right]=await Promise.all([min.boundingBox(),max.boundingBox()]);
      assert.ok(left && right && left.x+left.width<=right.x && Math.abs(left.y-right.y)<1);
      assert.ok(Math.abs(left.width-right.width)<=1 && left.height===right.height && left.height>=44);
      const currency=priceRange.getByRole("combobox",{name:"Currency (Optional)",exact:true});
      assert.deepEqual((await currency.locator("option").allTextContents()).sort(),["Any","GNF","USD"]);
      await currency.selectOption("USD");
      await field("q").fill("Maya");
      for(const [key,amount,included] of [["min_price","13",false],["min_price","12",true],["max_price","13",true],["max_price","11",false]]) {
        await min.fill(key==="min_price"?amount:""); await max.fill(key==="max_price"?amount:"");
        const result=await submit({q:"Maya",currency:"USD",[key]:amount});
        assert.equal(result.data.some(row=>row.display_name==="Maya Ellis (Demo)"),included);
        if(included) await maya.waitFor(); else await page.getByText("No published teachers match this search.").waitFor();
      }
      await min.fill("12"); await max.fill("12");
      await currency.selectOption("GNF");
      assert.equal((await submit({q:"Maya",currency:"GNF",min_price:"12",max_price:"12"})).meta.count,0);
      await page.getByText("No published teachers match this search.").waitFor();
      await field("q").fill(filters.q);
      for(const k of ["level","specialization","currency"]) await field(k).selectOption(filters[k]);
      await field("min_price").fill("0");
      await field("max_price").fill("12");
      assert.equal((await submit(filters)).meta.count,1);
      await maya.waitFor();
      console.info(width, "combined inclusive ceiling 12: OK");
      await page.getByText("Applied filters: Maya / B1 / Business English / USD / Min 0 / Max 12").waitFor();
      const sort=page.getByRole("combobox",{name:"Sort by"});
      for(const mode of ["name","newest","best_match"]){
        const [response]=await Promise.all([page.waitForResponse(r=>matches(r.url()) && r.request().method()==="GET"),sort.selectOption(mode)]);
        assert.equal(response.status(),200);
        assert.deepEqual(Object.fromEntries(new URL(response.url()).searchParams),{...filters,...(mode==="best_match"?{}:{sort:mode}),page:"1"});
        await maya.waitFor();
      }
      assert.equal((await submit(filters,200,true)).meta.count,1);
      await field("max_price").fill("11");
      assert.equal((await submit({...filters,max_price:"11"})).meta.count,0);
      await page.getByText("No published teachers match this search.").waitFor();
      assert.equal(await maya.count(),0);
      await field("max_price").fill("12");
      await field("min_price").fill("13");
      await submit({...filters,min_price:"13"},400);
      await page.getByRole("alert").filter({hasText:/maximum.*minimum/i}).waitFor();
      await field("min_price").fill("0");
      await field("currency").selectOption("");
      const withoutCurrency={...filters};
      delete withoutCurrency.currency;
      await submit(withoutCurrency,400);
      await page.getByRole("alert").filter({hasText:"Choose a currency to compare prices."}).waitFor();
      await field("currency").selectOption("USD");
      for(const q of ["Maya","speaking up","teaching diploma","business English","conversation"]) {
        await field("q").fill(q);
        const result=await submit({...filters,q});
        assert.ok(result.data.some(teacher=>teacher.display_name==="Maya Ellis (Demo)"));
        assert.ok(result.data.every(teacher=>teacher.currency==="USD" && Number(teacher.price)<=12 && teacher.levels.includes("B1")));
        await maya.waitFor();
      }
      await field("q").fill("Maya");
      // Fail one request at the network boundary, then retry against real Django.
      let release;
      const gate = new Promise(resolve=>{release=resolve;});
      const pattern = endpoint+"?**";
      await page.route(pattern,async route=>{await gate;await route.abort("failed");},{times:1});
      await search.click();
      try {await page.getByText("Loading teachers...").waitFor();} finally {release();}
      const alert = page.getByRole("alert");
      await alert.getByRole("button",{name:"Retry"}).waitFor();
      assert.equal(await maya.count(),0);
      await alert.getByRole("button",{name:"Retry"}).click();
      await maya.waitFor();
      assert.equal(await field("q").inputValue(),"Maya");
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    } finally {await browser.close();}
  });
}
