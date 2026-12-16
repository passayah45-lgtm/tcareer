import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";

const origin="http://127.0.0.1:3520",path="/courses/demo-delivery-updates-english";
const dir=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(dir?.startsWith("D:\\T-Career-Development\\evidence\\"));
for(const channel of ["chrome","msedge"]){
  const browser=await chromium.launch({channel});
  try{
    for(const [alias,action] of [["guest",null],["academic-publish-qa","Preview course"],["learner-qa","Enroll for free"],["dual-qa","Enroll for free"],["instructor-qa-moveeducation",null]]){
      const context=await browser.newContext({viewport:{width:1280,height:860}});
      const page=await context.newPage();
      await page.route(u=>u.origin!==origin,r=>r.abort());
      if(alias!=="guest"){
        const [email,password]=(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","role-security-acceptance",alias+".txt"),"utf8")).trim().split(/\r?\n/);
        await page.goto(origin+"/login?next="+encodeURIComponent(path));
        await page.locator("#login-email").fill(email);
        await page.locator("#login-password").fill(password);
        await page.getByRole("button",{name:"Sign in",exact:true}).click();
        await page.waitForURL(origin+path);
      }else await page.goto(origin+path);
      await page.getByRole("heading",{name:"Demo: Delivery updates English",exact:true}).waitFor();
      if(alias!=="guest") await page.waitForLoadState("networkidle");
      if(action) await page.getByRole("button",{name:action,exact:true}).waitFor();
      assert.equal(await page.getByRole("button",{name:"Enroll for free",exact:true}).count(),action==="Enroll for free"?1:0);
      assert.equal(await page.getByRole("button",{name:"Preview course",exact:true}).count(),action==="Preview course"?1:0);
      if(action==="Preview course"){
        await page.getByRole("button",{name:action,exact:true}).click();
        await page.getByText("Academic preview only. No learner progress is recorded.").waitFor();
        await page.getByText("Demo: Delivery updates vocabulary",{exact:true}).filter({visible:true}).last().click();
        await page.getByText("The arrival time tells us when the shipment is expected.",{exact:true}).last().waitFor();
      }
      for(const width of [1280,820,390])for(const theme of ["light","dark"]){
        await page.setViewportSize({width,height:860});
        await page.emulateMedia({colorScheme:theme});
        await page.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),alias+" overflow at "+width);
        if(action==="Preview course")await page.screenshot({path:join(dir,[channel,alias,width,theme].join("-")+".png")});
      }
      console.log(channel,alias,"passed");
      await context.close();
    }
    if(channel==="chrome"){
      const page=await browser.newPage();
      await page.route(u=>u.origin!==origin,r=>r.abort());
      const [email,password]=(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","role-security-acceptance","assessment-qa.txt"),"utf8")).trim().split(/\r?\n/);
      await page.goto(origin+"/login?next="+encodeURIComponent(path));
      await page.locator("#login-email").fill(email);
      await page.locator("#login-password").fill(password);
      await page.getByRole("button",{name:"Sign in",exact:true}).click();
      await page.waitForURL(origin+path);
      const catalogue=await (await page.request.get(origin+"/api/v1/courses/")).json();
      const course=catalogue.data.find(c=>c.slug==="demo-delivery-updates-english");
      assert.ok(course);
      await page.waitForLoadState("networkidle");
      const enroll=page.getByRole("button",{name:"Enroll for free",exact:true});
      if(await enroll.count()){await enroll.click();await page.waitForURL("**/learn/**");}
      await page.goto(origin+"/quiz/"+course.id);
      await page.getByRole("button",{name:/Shipping label/}).click();
      await page.getByRole("button",{name:"Submit quiz",exact:true}).click();
      await page.getByText(/0 out of 1 correct/).waitFor();
      await page.reload();
      await page.getByText(/Previous attempts \(/).click();
      await page.getByRole("button",{name:/Review attempt .*0%/}).first().click();
      await page.getByText(/0 out of 1 correct/).waitFor();
      console.log("chrome owned snapshot submission and historical review passed");
      await page.close();
    }
  }finally{await browser.close();}
}
