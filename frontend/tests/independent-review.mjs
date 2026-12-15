import assert from "node:assert/strict";
import {join} from "node:path";
import {chromium} from "playwright";
import {localOrigin} from "./local-origin.mjs";

const accounts=JSON.parse(process.env.ROLE_AUDIT_USERS);
assert.ok(Object.values(accounts).every(([email])=>email.endsWith("@role-audit.example.test")));
const proxy=await localOrigin(process.env.TCAREER_CATALOGUE_QA==="1"?"http://127.0.0.1:3529":"http://127.0.0.1:3527",process.env.TCAREER_TEST_API);
const browser = await chromium.launch({channel:process.env.TCAREER_QA_BROWSER === "msedge" ? "msedge" : "chrome"});
try{
  for(const [role,width] of [["lead",1280],["reviewer",390]]){
    const ctx=await browser.newContext({viewport:{width,height:850},colorScheme:role==="lead"?"light":"dark"});
    try{
      await ctx.route(url=>url.origin!==proxy.origin,route=>route.abort());
      const p=await ctx.newPage();
      await p.goto(proxy.origin+"/login");
      await p.locator("#login-email").fill(accounts[role][0]);
      await p.locator("#login-password").fill(accounts[role][1]);
      await p.getByRole("button",{name:"Sign in",exact:true}).click();
      await p.waitForURL(proxy.origin+"/reviewer/dashboard");
      await p.getByText("Total assignments",{exact:true}).waitFor();
      for(const metric of ["Total assignments","Overdue","Completed","Approval rate","Changes requested","Rejected"]){
        assert.ok(await p.getByRole("link",{name:new RegExp(metric)}).isVisible());
      }
      await p.getByRole("link",{name:role==="lead"?"Assign a lesson":"Open queue"}).click();
      if(role==="lead"){
        await p.getByLabel("Course and reviewer",{exact:false}).selectOption({index:1});
        await p.getByRole("combobox",{name:/^Lesson/}).selectOption({label:"Giving directions"});
        await p.getByRole("button",{name:"Assign lesson",exact:true}).click();
        await p.getByText("Lesson assigned.",{exact:true}).waitFor();
      }else{
        await p.getByRole("link").filter({hasText:"lesson review"}).first().waitFor();
        await p.getByLabel("Search assignments").fill("directions");
        await p.getByRole("button",{name:"Search",exact:true}).click();
        await p.getByText("1 matching assignment",{exact:true}).waitFor();
        const row=p.getByRole("link").filter({hasText:"Giving directions"});
        const href=await row.getAttribute("href");
        await p.goto(proxy.origin+href.split("?")[0]);
        await p.getByText("Use the station as your starting point.",{exact:true}).waitFor();
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await p.setViewportSize({width,height:850});
          await p.emulateMedia({colorScheme:theme});
          await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
          assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
          await p.screenshot({fullPage:true,animations:"disabled",path:join(process.env.TCAREER_EVIDENCE_DIR,`lesson-${width}-${theme}.png`)});
        }
        await p.getByRole("button",{name:"Submit review",exact:true}).click();
        await p.getByText("Choose a review decision before submitting.").waitFor();
        assert.ok(await p.getByLabel("Lesson review decision").evaluate(el=>el===document.activeElement));
        await p.getByLabel("Lesson review decision").selectOption("approve");
        await p.getByLabel("Clarity").fill("The directions are clear.");
        await p.getByRole("button",{name:"Submit review",exact:true}).click();
        await p.getByText("Lesson review submitted.",{exact:true}).waitFor();
        await p.getByRole("link",{name:"Back to review queue"}).click();
        await p.getByRole("link").filter({hasText:"assessment review"}).first().click();
        await p.getByRole("heading",{name:"Choose the greeting."}).waitFor();
        await p.getByLabel("Review notes").fill("Include the context for the greeting.");
        await p.getByRole("button",{name:"Submit question review"}).click();
        await p.getByText("Question review submitted.",{exact:true}).waitFor();
      }
      for(const viewport of [1280,820,390])for(const theme of ["light","dark"]){
        await p.setViewportSize({width:viewport,height:850});
        await p.emulateMedia({colorScheme:theme});
        await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        await p.screenshot({animations:"disabled",path:join(process.env.TCAREER_EVIDENCE_DIR,`${role}-${viewport}-${theme}.png`)});
      }
    }finally{await ctx.close();}
  }
}finally{await browser.close();await proxy.close();}
