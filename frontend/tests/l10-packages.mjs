import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const designOnly=process.env.TCAREER_PACKAGE_DESIGN_ONLY==="1";
const origin=process.env.TCAREER_PACKAGE_ORIGIN||"http://127.0.0.1:3564";
assert.equal(new URL(origin).hostname,"127.0.0.1");
const home=origin==="http://127.0.0.1:3576"?"D:/T-Career-Development/l10-checkout-ux":[ "http://127.0.0.1:3570","http://127.0.0.1:3574"].includes(origin)?"D:/T-Career-Development/l10-package-review-1213":"D:/T-Career-Development/l10-phase-b-1213";
const fixture=JSON.parse(await readFile(join(home,"fixture.json"),"utf8"));
const evidence=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(evidence.replaceAll("\\","/").startsWith("D:/T-Career-Development/evidence/"));
for(const channel of ["chrome","msedge"]){
 const browser=await chromium.launch({channel});
 try{
  for(const role of ["student","instructor"]){
   const ctx=await browser.newContext(),page=await ctx.newPage();
   try{
    await page.route(u=>u.origin!==origin,r=>r.abort());
    const errors=[];page.on("pageerror",e=>errors.push(e.name));
    page.on("response",r=>{const path=new URL(r.url()).pathname;
      if(path.startsWith("/api/v1/local-packages/")&&r.status()>=400)errors.push(r.status()+" "+path.replace(/[a-f0-9-]{36}/g,"{id}"));
    });
    const learner=role==="student";
    const path=learner?(designOnly?"/language-learning/packages":"/language-learning/lessons/"+fixture.trial):"/instructor/language-teaching/packages";
    const [email,pw]=(await readFile(join(home,"private",role+".txt"),"utf8")).trim().split(/\r?\n/);
    await page.goto(origin+"/login?next="+encodeURIComponent(path));
    await page.getByLabel(/^Email/).fill(email);await page.getByLabel(/^Password/).first().fill(pw);
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    if(designOnly){
      const capture=async name=>{
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await page.setViewportSize({width,height:900});await page.emulateMedia({colorScheme:theme});
          await page.evaluate(t=>{document.documentElement.classList.toggle("dark",t==="dark");window.scrollTo(0,0)},theme);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
          await page.screenshot({path:join(evidence,[channel,name,width,theme].join("-")+".png")});
        }
      };
      if(learner){await page.getByRole("button",{name:"Review option"}).first().waitFor();await capture("one-time-packages")}
      else{
        await page.getByLabel(/Price per lesson/).waitFor();await capture("offer-editor");
        await page.getByRole("button",{name:"Regular lessons",exact:true}).click();
        await page.getByLabel("Lesson status").selectOption("cancelled");
        await page.getByText(/Lesson [0-9A-F]{8}/).first().waitFor();await capture("cancelled-history");
      }
      assert.deepEqual(errors,[]);console.log(channel,role,"read-only design evidence passed");continue;
    }
    if(learner){
      await page.getByRole("link",{name:"View demonstration package options"}).click();
      const cards=page.getByRole("button",{name:"Review option"});
      await cards.first().waitFor();assert.equal(await cards.count(),4);
      for(let i=0;i<4;i++){
        await cards.nth(i).click();
        await page.getByRole("region",{name:"Checkout preview"}).getByText(/A quote does not grant lesson credits/).waitFor();
      }
      await page.getByRole("button",{name:"Save demonstration quote"}).click();
      await page.getByText("No credits have been issued.").waitFor();
      await page.getByRole("button",{name:"Close details"}).click();
      await page.getByRole("button",{name:/Morgan.*4 lessons.*Confirmed demonstration/}).first().click();
      await page.getByText(/4 available.*0 reserved/).waitFor();
      const slot=page.getByLabel(/Available time/);
      await slot.locator("option").nth(1).waitFor({state:"attached"});
      const future=await slot.locator("option").evaluateAll(opts=>opts.map(o=>o.value).find(v=>Date.parse(v)>Date.now()+3*86400000));
      assert.ok(future,"An eligible lesson outside the cancellation cutoff is required");
      await slot.selectOption(future);await page.getByRole("button",{name:"Reserve one credit"}).click();
      await page.getByText(/3 available.*1 reserved/).waitFor();
      await page.getByRole("button",{name:"Cancel lesson",exact:true}).click();
      await page.getByRole("button",{name:"Confirm cancellation"}).click();
      await page.getByText(/4 available.*0 reserved/).waitFor();
    }else{
      await page.getByText(/Approved demonstration revision/).waitFor();
      await page.getByLabel(/Price per lesson/).waitFor();
      assert.equal(await page.getByLabel(/Price per lesson/).inputValue(),"14.00");
      await page.getByLabel(/Price per lesson/).fill("15");
      assert.match(await page.getByRole("group",{name:"Available packages (Optional)"}).innerText(),/\$180\.00/);
      if(new URL(origin).port==="3574"){
        assert.equal(await page.getByRole("group",{name:"Available packages (Optional)"}).locator("label").first().evaluate(e=>getComputedStyle(e).borderTopStyle),"solid");
      }
      await page.getByLabel(/Price per lesson/).fill("14.00");
      await page.getByRole("button",{name:/Upcoming regular lessons/}).click();
      assert.equal(await page.getByLabel("Lesson status").inputValue(),"upcoming");
      await page.getByLabel("Lesson status").selectOption("cancelled");
      await page.getByText(/Lesson [0-9A-F]{8}/).first().waitFor();
      await page.getByRole("button",{name:"Teaching offers",exact:true}).click();
      assert.equal(await page.getByText("Package history",{exact:true}).count(),0);
    }
    if(new URL(origin).port==="3574"){
      if(learner){
        await page.getByRole("link",{name:"My teacher subscriptions"}).click();
        await page.getByRole("heading",{name:"Monthly teacher plans"}).waitFor();
        const funded=page.locator("article").filter({has:page.getByText("Active",{exact:true})}).first();
        await funded.getByText("Choose terms for the next cycle").click();
        const preference=page.waitForResponse(r=>r.url().endsWith("/preference/")&&r.request().method()==="POST");
        await funded.getByRole("button",{name:/Accept 8 lessons/}).click();
        const saved=await preference;
        assert.ok(saved.ok(),"Future plan status "+saved.status()+" "+(saved.ok()?"":(await saved.text()).slice(0,350)));
        await funded.getByText(/Next plan: 8 lessons/).waitFor();
        await funded.getByRole("button",{name:"Stop future renewal"}).click();
        await funded.getByText(/No renewal at cycle end/).waitFor();
        await funded.getByRole("button",{name:"View cycle lessons and credits"}).click();
        await funded.getByText("Schedule next lesson").waitFor();
        await funded.getByRole("button",{name:"Close details"}).click();
        await page.getByRole("button",{name:/16 lessons per month/}).click();
        await page.getByRole("button",{name:"Request demonstration subscription"}).click();
        await page.getByText("Awaiting confirmation",{exact:true}).first().waitFor();
        await page.getByText(/4 available .*0 reserved .*0 consumed .*0 restricted/).first().waitFor();
      }else{
        await page.getByRole("button",{name:/Active subscriptions/}).click();
        await page.getByRole("heading",{name:"Teacher subscriptions"}).waitFor();
        await page.getByText("Alex",{exact:true}).first().waitFor();
        await page.getByRole("button",{name:"View subscription lessons"}).click();
        assert.equal(await page.getByLabel("Lesson funding").inputValue(),"cycle");
        await page.getByRole("button",{name:/Active subscriptions/}).click();
      }
    }
    for(const width of [1280,820,390])for(const theme of ["light","dark"]){
      await page.setViewportSize({width,height:900});await page.emulateMedia({colorScheme:theme});
      await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
      assert.deepEqual(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1?[]:[...document.querySelectorAll("main *")].filter(e=>e.getBoundingClientRect().right>innerWidth+1&&e.clientWidth).map(e=>e.tagName+"."+e.className).slice(0,8)),[],"Horizontal overflow "+role+" "+width);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Viewport overflow "+role+" "+width);
      await page.screenshot({path:join(evidence,[channel,role,width,theme].join("-")+".png")});
    }
    assert.deepEqual(errors,[]);
    console.log(channel,role,"passed, 3 widths x 2 themes");
   }finally{await ctx.close()}
  }
 }finally{await browser.close()}
}
