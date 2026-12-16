// Read-only acceptance checks against the running local Sprint 2 preview.
import {test} from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {previewOrigin} from "./local-origin.mjs";
const {chromium}=createRequire(import.meta.url)("playwright");
const origin=previewOrigin("http://127.0.0.1:3000");
const endpoint=previewOrigin("http://127.0.0.1:8000")+"/api/v1/english/teachers/";
function diagnostics(page,width){
  const events=[],remember=value=>{events.push(value);if(events.length>30)events.shift();};
  page.on("response",r=>{if(new URL(r.url()).pathname===new URL(endpoint).pathname)remember(["teachers",r.status()]);});
  page.on("requestfailed",r=>{if(new URL(r.url()).pathname===new URL(endpoint).pathname)remember(["teachers",r.failure()?.errorText?.match(/net::ERR_\w+/)?.[0]??"failed"]);});
  page.on("pageerror",e=>remember(["page error",e.name]));
  page.on("console",m=>{if(m.type()==="error")remember(["console",m.text().match(/net::ERR_\w+|status of \d{3}/)?.[0]??"browser error"]);});
  return {
    async snapshot(stage){
      const values=await page.locator("form:has([name=q]) [name]").evaluateAll(els=>
        Object.fromEntries(els.map(el=>[el.name,el.value.slice(0,80)]))).catch(()=>null);
      remember([stage,values]);
    },
    async fail(error){
      await this.snapshot("at failure");
      console.error("Filter reset evidence",JSON.stringify({width,events}));
      throw error; // Keep the original assertion, expected/actual and locator stack.
    }
  };
}
for(const width of [1280,390]){
  test("Inline price validation and service failure recovery at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    let evidence;
    try{
      const page=await browser.newPage({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390});
      evidence=diagnostics(page,width);
      await page.goto(origin+"/language-learning/teachers");
      const maya=page.getByRole("link",{name:"Maya Ellis (Demo)",exact:true});
      await maya.waitFor();
      const form=page.locator("form").filter({has:page.locator("[name=q]")});
      const directory=page.locator("section").filter({has:form});
      const field=k=>form.locator('[name="'+k+'"]');
      const search=form.getByRole("button",{name:"Search teachers"});
      await field("currency").selectOption("USD");
      await field("min_price").fill("13");await field("max_price").fill("12");
      await search.click();
      const message="Maximum price must not be below minimum.";
      const alert=directory.getByRole("alert");
      await alert.filter({hasText:message}).waitFor();
      assert.equal((await alert.innerText()).trim(),message);
      assert.equal(await directory.getByRole("button",{name:"Retry"}).count(),0);
      assert.equal(await form.getByRole("alert").count(),1);
      for(const [name,value] of [["min_price","13"],["max_price","12"]]){
        const control=field(name);
        assert.equal(await control.inputValue(),value);
        assert.equal(await control.getAttribute("aria-invalid"),"true");
        assert.equal(await control.getAttribute("aria-describedby"),await alert.getAttribute("id"));
        assert.notEqual(await control.evaluate(async el=>{
          // The DOM marks the field invalid before its border finishes transitioning.
          void getComputedStyle(el).borderColor;
          await Promise.all(el.getAnimations().map(a=>a.finished));
          return getComputedStyle(el).borderColor;
        }),
          await field("q").evaluate(el=>getComputedStyle(el).borderColor));
      }
      await form.getByRole("button",{name:"Clear filters"}).click();await maya.waitFor();
      for(const k of ["q","level","specialization","currency","min_price","max_price"]){
        assert.equal(await field(k).inputValue(),"");assert.equal(await field(k).getAttribute("aria-invalid"),null);
      }
      assert.equal(await directory.getByRole("alert").count(),0);
      const reference="0123456789abcdef0123456789abcdef";
      await page.route(endpoint+"?**",r=>r.fulfill({status:500,json:{errors:{code:"server_error",
        detail:"Internal test-only diagnostic",request_id:reference}}}),{times:1});
      await search.click();
      const retry=directory.getByRole("button",{name:"Retry"});
      await retry.waitFor();assert.ok(!(await alert.innerText()).includes(reference));
      await alert.getByText("Something went wrong. Please try again later.",{exact:true}).waitFor();
      assert.ok(!(await alert.innerText()).includes("Internal test-only diagnostic"));
      await retry.click();await maya.waitFor();
    }catch(e){if(evidence)await evidence.fail(e);throw e;}finally{await browser.close();}
  });
  test("Clear filters and restore discovery in Chrome at "+width,async()=>{
    const browser=await chromium.launch({channel:"chrome"});
    let evidence;
    try{
      const page=await browser.newPage({viewport:{width,height:850},isMobile:width===390,hasTouch:width===390});
      evidence=diagnostics(page,width);
      page.setDefaultTimeout(6500);
      await page.goto(origin+"/language-learning/teachers?q=old&level=B1&specialization=business&currency=USD&min_price=0&max_price=12&page=2&source=review#directory");
      const maya=page.getByRole("link",{name:"Maya Ellis (Demo)",exact:true});
      await maya.waitFor();
      const form=page.locator("form").filter({has:page.locator("[name=q]")});
      const field=k=>form.locator('[name="'+k+'"]');
      const clear=form.getByRole("button",{name:"Clear filters",exact:true});
      const search=form.getByRole("button",{name:"Search teachers"});
      async function reset(button=clear){
        await evidence.snapshot("before reset");
        const [response]=await Promise.all([page.waitForResponse(r=>{
          const url=new URL(r.url());return url.origin+url.pathname===endpoint && url.searchParams.toString()==="page=1";
        }),button.click()]);
        await evidence.snapshot("after reset");
        assert.equal(response.status(),200);
        await maya.waitFor();
        for(const k of ["q","level","specialization","currency","min_price","max_price"])assert.equal(await field(k).inputValue(),"");
        const url=new URL(page.url());
        assert.equal(url.search,"?source=review");assert.equal(url.hash,"#directory");
        const result=await response.json();
        const count=result.meta.count;
        assert.ok(result.data.some(teacher=>teacher.display_name==="Maya Ellis (Demo)"));
        await page.getByText(count+" verified English teacher"+(count===1?"":"s"),{exact:true}).waitFor();
        assert.equal(await page.locator("section").filter({has:form}).getByRole("alert").count(),0);
        assert.equal(await page.getByText(/Applied filters:/).count(),0);
      }
      await field("q").fill("unsent edit");
      await reset();
      await field("q").fill("Maya");
      for(const [k,v] of Object.entries({level:"B1",specialization:"business",currency:"USD"}))await field(k).selectOption(v);
      await field("min_price").fill("0");await field("max_price").fill("12");
      await search.click();await page.getByText(/Applied filters:.*Maya/).waitFor();
      await reset();
      await field("q").fill("does not match");await search.click();
      const empty=page.getByRole("region",{name:"No matching teachers"});
      await empty.getByText("No published teachers match this search.").waitFor();
      assert.equal(await maya.count(),0);
      await reset(empty.getByRole("button",{name:"Clear filters"}));
      await field("currency").selectOption("USD");await field("min_price").fill("13");await field("max_price").fill("12");
      await search.click();await page.getByRole("alert").filter({hasText:/maximum.*minimum/i}).waitFor();await reset();
      for(const recover of ["retry","clear"]){
        await page.route(endpoint+"?**",r=>r.abort("failed"),{times:1});
        await search.click();const retry=page.getByRole("alert").getByRole("button",{name:"Retry"});
        await retry.waitFor();
        assert.equal(await empty.count(),0);assert.equal(await maya.count(),0);
        if(recover==="retry"){await retry.click();await maya.waitFor();}
        else await reset();
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    }catch(e){if(evidence)await evidence.fail(e);throw e;}finally{await browser.close();}
  });
}
