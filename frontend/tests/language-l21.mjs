// Only the isolated QA fixture created by learning_gate.py; never use acceptance accounts.
import {chromium} from "playwright";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";

const origin="http://127.0.0.1:3544", path="/language-learning/languages";
const out=process.env.TCAREER_EVIDENCE_DIR;
assert(out && out.replaceAll("\\","/").startsWith("D:/T-Career-Development/evidence/"));
console.log(out);
for(const channel of ["chrome","msedge"]){
  const browser=await chromium.launch({channel});
  try {
    let teacherSeen=false;
    for(const [role,destination] of [["browser",""],["publisher","/manage"],["teacher","/fr/offer"],
      ["author","/fr/academic"],["reviewer","/fr/review"],["teacher","/fr/offer"],["browser","/fr/teachers"]]){
      console.log(channel,role);
      const p=await browser.newPage();
      p.setDefaultTimeout(12000);
      await p.route(u=>u.origin!==origin,r=>r.abort());
      const errors=[];
      p.on("pageerror",err=>errors.push(err.name));
      p.on("response",r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname)});
      const button=name=>p.getByRole("button",{name,exact:true});
      const goto=suffix=>p.goto(origin+path+suffix,{waitUntil:"domcontentloaded"});
      async function layouts(view){
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await p.setViewportSize({width,height:900});
          await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
          await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
          await p.evaluate(()=>document.fonts.ready);
          await p.screenshot({path:join(out,[channel,view,width,theme].join("-")+".png"),fullPage:true});
          assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),view+" overflow "+width);
        }
      }
      const [email,password]=(await readFile("D:/T-Career-Development/learning-l21-1211/private/"+role+".txt","utf8")).trim().split(/\r?\n/);
      assert.equal(email,role+"@l21.example.test");
      await p.goto(origin+(role==="publisher"?"/login":"/login?next="+encodeURIComponent(path+destination)));
      await p.locator("#login-email").fill(email);
      await p.locator("#login-password").fill(password);
      await button("Sign in").click();
      const account=p.getByTitle("Account and workspaces");
      const switcher=p.getByRole("navigation",{name:"Switch workspace"});
      if(role==="publisher"){
        await p.waitForURL(origin+"/language-learning/academic");
        await button("Publication queue").waitFor();
        assert.equal(await button("Academic review").count(),0);
        assert.equal(await button("New material").count(),0);
        assert.equal(await p.locator('a[href="/language-learning"],a[href="/jobs"],a[href="/tracks"],a[href="/courses"],#desktop-search').count(),0);
        await account.click();
        await switcher.waitFor();
        assert.deepEqual(await switcher.locator("a").allTextContents(),["Academic publishing","Professional categories"]);
        await layouts("publisher-menu");
        await account.press("Escape");
        await p.getByRole("link",{name:"Manage languages",exact:true}).click();
      }
      await p.waitForURL(origin+path+destination);
      if(destination==="/fr/teachers"){
        await p.getByRole("link",{name:"QA Teacher",exact:true}).click();
        await p.getByText("Online booking is not available for this language.").waitFor();
        await layouts("profile");
      } else if(role==="browser"){
        await p.locator('bdi[lang="ar"][dir="rtl"]').waitFor();
        for(const text of ["Français","العربية","हिंदी","普通话","日本語","한국어"])
          await p.locator("bdi").filter({hasText:new RegExp("^"+text+"$")}).waitFor();
        assert.equal(await p.evaluate(()=>getComputedStyle(document.body).direction),"ltr");
        await layouts("catalogue");
        const search=p.getByLabel(/Search languages/);
        await search.fill("العربية");
        assert.equal(await p.locator("bdi[lang=fr]").count(),0);
        await search.fill("");
        await p.locator('a[href="'+path+'/fr"]').click();
        await p.locator('[name="target_level"]').selectOption("Discovery");
        await p.getByLabel("Grammar",{exact:true}).check();
        await layouts("plan");
        const response=p.waitForResponse(r=>r.request().method()==="PUT"&&r.url().endsWith("/learning/fr/plan/"));
        await button("Save learning plan").click();
        assert.equal((await response).status(),200);
        await p.reload();
        assert.equal(await p.locator('[name="target_level"]').inputValue(),"Discovery");
        await p.locator('a[href*="/fr/material/"]').filter({hasText:"À la clinique"}).click();
        await p.getByRole("button",{name:/Start practice/}).or(p.getByRole("link",{name:/(Resume|Review) practice/})).first().click();
        const answer=p.getByLabel("Bonjour",{exact:true});
        await answer.waitFor();
        if(await answer.isEnabled()){
          await answer.check();
          await button("Finish practice").click();
        }
        await p.getByText(/1 of 1 objective answers correct/).waitFor();
        await goto("/manage");
        await p.getByText("This workspace is not available.").waitFor();
      } else if(role==="publisher"){
        await button("Add language").click();
        const id="qa-"+Date.now().toString().slice(-7);
        assert.equal(await p.locator("[name=code]").evaluate(i=>i.required),false);
        for(const [field,value] of Object.entries({...(channel==="chrome"?{}:{code:id}),display_name:"QA only "+id,native_name:"اختبار",script:"Arabic"}))
          await p.locator('[name="'+field+'"]').fill(value);
        await p.locator("[name=direction]").selectOption("rtl");
        await layouts("configure");
        await button("Save language").click();
        await p.getByText("Language saved.").waitFor();
        await p.reload();
        const saved=p.getByRole("button",{name:new RegExp("QA only "+id)});
        await saved.waitFor();
        const code=await saved.locator("bdi").getAttribute("lang");
        if(channel==="chrome")assert.match(code,/^x-[a-f0-9]{8}$/);
        else assert.equal(code,id);
        await saved.click();
        assert.equal(await p.locator("[name=code]").inputValue(),code);
        await button("Cancel").click();
        await p.goto(origin+"/language-learning");
        await p.getByRole("alert").filter({hasText:"Access restricted."}).waitFor();
        await goto("/manage");
        await saved.waitFor();
        assert.equal(await saved.locator('bdi[dir="rtl"]').textContent(),"اختبار");
      } else {
        await p.getByRole("heading",{name:role==="teacher"?"Your application":role==="author"?"French academic publishing":"French teaching applications"}).waitFor();
        if(role==="author")await p.getByText(/À la clinique/).first().waitFor();
        if(role==="reviewer")await p.getByText(/No .*|QA Teacher/).first().waitFor();
        if(role==="teacher"){
          if(!teacherSeen){
            const field=p.locator("#offer-public-name");
            if(!(await field.inputValue())){
              await field.fill("QA Teacher");
              await p.getByLabel(/Biography/).fill("Synthetic French teaching demonstration only.");
              await p.getByLabel(/Qualifications/).fill("QA fixture only. Not a genuine teaching credential.");
              await p.getByLabel("Discovery",{exact:true}).check();
              await p.getByLabel("Business",{exact:true}).check();
              await p.getByLabel(/Opt in to public French/).check();
              const submit=p.waitForResponse(r=>r.request().method()==="PUT"&&r.url().endsWith("/learning/fr/teaching-offer/"));
              await button("Submit application").click();
              assert.equal((await submit).status(),200);
            }
            teacherSeen=true;
          }else{
            const publish=button("Publish approved offer");
            if(await publish.isVisible())await publish.click();
            await p.getByText(/Your teaching profile is visible/).first().waitFor();
          }
        }
        if(role==="reviewer"){
          const approve=button("Approve French capability and offer");
          await approve.or(button("Suspend offer")).waitFor();
          if(await approve.isVisible()){
            await layouts("application");
            await approve.click();
          }
          await button("Suspend offer").waitFor();
        }
        await layouts(role);
        if(role==="author"){
          assert.equal(await button("Publication queue").count(),0);
          assert.equal(await button("Academic review").count(),0);
          await button("New material").waitFor();
        }
        if(role==="teacher" && await p.getByText(/Your teaching profile is visible/).first().isVisible()){
          assert.equal(await p.getByText("My Courses",{exact:true}).count(),0);
          await account.click();
          await switcher.waitFor();
          assert.deepEqual(await switcher.locator("a").allTextContents(),["Course instructor","Language teaching","AI evaluation"]);
          await switcher.getByText("Course instructor").click();
          await p.getByRole("heading",{name:"Instructor dashboard"}).waitFor();
          await account.click();
          await switcher.getByText("Language teaching").click();
          await p.waitForURL(origin+path+"/fr/offer");
          await p.getByRole("heading",{name:"Your application"}).waitFor();
        }
      }
      assert.deepEqual(errors,[]);
      await p.close();
    }
  } finally {await browser.close()}
}
