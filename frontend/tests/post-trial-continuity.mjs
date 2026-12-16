// Real installed browsers; synthetic learner and fixture IDs from the isolated L10 seed.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const home="D:/T-Career-Development/l10-phase-a-1212";
const origin="http://127.0.0.1:3560", path="/language-learning/lessons/";
const fixture=JSON.parse(await readFile(join(home,"fixture.json"),"utf8"));
const [email,password]=(await readFile(join(home,"private/learner.txt"),"utf8")).trim().split(/\r?\n/);
for(const [channel,width] of [["chrome",1280],["msedge",390]]){
  const browser=await chromium.launch({channel});
  try {
    const page=await browser.newPage({viewport:{width,height:900}});
    await page.route("**/*",route=>{
      const url=new URL(route.request().url());
      return ["data:","blob:"].includes(url.protocol)||url.origin===origin?route.continue():route.abort();
    });
    await page.goto(origin+"/login?next="+encodeURIComponent(path+fixture.available.booking));
    await page.getByLabel(/^Email/).fill(email);
    await page.getByLabel(/^Password/).first().fill(password);
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    await page.waitForURL("**"+path+fixture.available.booking);
    const region=page.getByRole("region",{name:"After your English trial"});
    await region.waitFor();
    assert.equal(await region.getByText("Published feedback").count(),0);
    assert.equal(await region.getByText("Assigned homework").count(),0);
    await region.getByText(/not available to purchase/).waitFor();
    await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,channel+"-available.png")});
    await region.getByRole("link",{name:"Continue learning with this teacher"}).click();
    await page.waitForURL("**/language-learning/teachers/"+fixture.available.offer);
    await page.getByRole("heading",{name:/Avery Morgan/}).first().waitFor();
    await page.goto(origin+path+fixture.available.booking);
    await region.getByRole("link",{name:"Recommended learning activities"}).click();
    await page.waitForURL("**/language-learning/plan");
    await page.goto(origin+path+fixture.withdrawn.booking);
    await region.getByText(/no longer available/).waitFor();
    assert.equal(await region.getByRole("link",{name:"Continue learning with this teacher"}).count(),0);
    await region.getByRole("link",{name:"Find another English teacher"}).waitFor();
    await page.screenshot({path:join(process.env.TCAREER_EVIDENCE_DIR,channel+"-withdrawn.png")});
    for(const [label,target] of [["Lesson report","#automatic-lesson-report"],["Published feedback","#feedback"],["Assigned homework","#homework"]]){
      await page.goto(origin+path+fixture.withdrawn.booking);
      await region.getByRole("link",{name:label,exact:true}).click();
      await page.waitForURL("**/materials"+target);
      await page.locator(target).waitFor();
      if(target==="#automatic-lesson-report") await page.getByRole("region",{name:"Automatic lesson report"}).waitFor();
      if(target==="#feedback") await page.locator(target).getByText("You practiced introducing yourself.").waitFor();
      if(target==="#homework") await page.locator(target).getByRole("button",{name:/Practice greetings/}).waitFor();
    }
    console.log(channel,width,"passed: login, completed trial, exact offer, plan, withdrawn offer, historical records");
  }finally{await browser.close();}
}
