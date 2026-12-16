// Non-destructive smoke check on the isolated, already seeded personal preview.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const origin=process.env.TCAREER_REVIEW_WORKSPACE==="1"?"http://127.0.0.1:3526":"http://127.0.0.1:3524";
const browser=await chromium.launch({channel:"chrome"});
try{
  for(const alias of ["lead-phase2","reviewer-phase2"]){
    const ctx=await browser.newContext();
    try{
      await ctx.route(url=>url.origin!==origin,r=>r.abort());
      const [email,password]=(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","independent-review-qa",alias+".txt"),"utf8")).trim().split(/\r?\n/);
      assert.equal(email,alias+"@classroom.example.test");
      const page=await ctx.newPage();
      await page.goto(origin+"/login");
      await page.locator("#login-email").fill(email);
      await page.locator("#login-password").fill(password);
      const login=page.waitForResponse(r=>r.url()===origin+"/api/v1/auth/login/");
      await page.getByRole("button",{name:"Sign in",exact:true}).click();
      const signed=(await (await login).json()).data;
      assert.equal(signed.user.role,"internal");
      await page.waitForURL(origin+"/reviewer/dashboard");
      await page.getByText("Total assignments",{exact:true}).waitFor();
      const version=process.env.TCAREER_REVIEW_WORKSPACE==="1"?"after":"before";
      const capture=async(view)=>{
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await page.setViewportSize({width,height:850});
          await page.emulateMedia({colorScheme:theme});
          await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),view+" overflow");
          await page.screenshot({animations:"disabled",path:join(process.env.TCAREER_EVIDENCE_DIR,`${version}-${alias}-${view}-${width}-${theme}.png`)});
        }
      };
      await capture("dashboard");
      const permission=await ctx.request.get(origin+"/api/v1/courses/mine/",{headers:{Authorization:"Bearer "+signed.access}});
      assert.equal(permission.status(),403);
      if(alias==="lead-phase2"){
        const link=page.getByRole("link",{name:"Assign a lesson"});
        await link.focus();
        assert.ok(await link.evaluate(el=>el===document.activeElement));
        await link.press("Enter");
        await page.getByRole("combobox",{name:/Course and reviewer/}).selectOption({index:1});
        await page.getByRole("combobox",{name:/^Lesson/}).selectOption({index:1});
        assert.ok(await page.getByRole("button",{name:"Assign lesson",exact:true}).isEnabled());
      }else{
        if(version==="after"){
          for(const metric of ["Total assignments","Overdue","Completed","Approval rate","Changes requested","Rejected"]){
            await page.getByRole("link",{name:new RegExp(metric)}).click();
            await page.getByRole("heading",{name:"Review queue",exact:true}).waitFor();
            await page.getByText(/matching assignment|No review assignments/).first().waitFor();
            await page.getByRole("link",{name:"Dashboard",exact:true}).last().click();
          }
        }
        const link=page.getByRole("link",{name:"Open queue"});
        await link.focus();
        assert.ok(await link.evaluate(el=>el===document.activeElement));
        await link.press("Enter");
        await page.locator('a[href*="/reviewer/questions/"]').first().waitFor();
        await capture("queue");
        await page.locator('a[href*="/reviewer/questions/"]').first().click();
        await page.getByRole("button",{name:"Submit question review"}).waitFor();
        await page.getByRole("heading",{name:/expected delivery time/i}).waitFor();
      }
      console.log(alias+": signed in, correct landing, scoped work visible, teaching denied; no academic write.");
    }finally{await ctx.close();}
  }
}finally{await browser.close();}
