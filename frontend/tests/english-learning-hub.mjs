// Read-only acceptance: never enter or consume the owner's waiting classroom.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const origin=process.env.TCAREER_WORKSPACE_REVIEW==="1"?"http://localhost:3467":"http://localhost:3457";
const browser=await chromium.launch({channel:"chrome"});
try{
  for(const role of ["student","instructor"]){
    const ctx=await browser.newContext();
    const p=await ctx.newPage(),base=role==="student"?"/language-learning":"/instructor/language-teaching";
    const dest=base+"/dashboard";
    const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-qa-canvasowner.json"),"utf8"));
    const loginPage=await p.goto(origin+"/login?next="+encodeURIComponent(dest));
    assert.equal(loginPage.status(),200,"Local sign-in document unavailable");
    p.on("pageerror",err=>console.error("Uncaught browser error:",err.name));
    await p.locator("[name=email]").fill(creds.email);
    await p.locator("[name=password]").fill(creds.password);
    const signed=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/auth/login/")&&r.request().method()==="POST");
    await p.getByRole("button",{name:"Sign in",exact:true}).click();
    assert.equal((await (await signed).json()).data.user.role,role);
    await p.waitForURL(origin+dest);
    for(const width of [1280,820,390]){
      await p.setViewportSize({width,height:850});
      const started=performance.now();
      await p.goto(origin+dest);
      await p.getByRole("heading",{name:"Learning records",exact:true}).waitFor();
      await p.getByRole("link",{name:"Overview",exact:true}).click();
      await p.getByText("Verified learner time",{exact:true}).waitFor();
      assert.equal(await p.locator("body").evaluate(b=>b.scrollWidth>innerWidth+1),false);
      console.log(role,width,"dashboard + QA overview navigation",Math.round(performance.now()-started),"ms");
      for(const [v,label] of [["words","Vocabulary"],["corrections","Grammar corrections"],["skills","Skill assessments"],["feedback","Published feedback"],["homework","Homework"],["lessons","Lesson history"],["people",role==="student"?"My teachers":"My learners"]]){
        await p.getByRole("navigation",{name:"Learning records"}).getByRole("link",{name:label,exact:true}).click();
        await p.locator("article").first().waitFor();
        /* Exclude only the framework navigation announcer. */        assert.equal(await p.locator("[role=alert]:not(#__next-route-announcer__)").count(),0);
        assert.equal(await p.locator("body").evaluate(b=>b.scrollWidth>innerWidth+1),false);
        if(v==="homework"){
          const target=await p.getByRole("link",{name:"Open homework"}).first().getAttribute("href");
          assert.match(target,/#homework-[a-f0-9-]{36}$/);
        }
      }
      await p.getByRole("link",{name:"View real progress"}).click();
      await p.getByText(/No .* records match this view/).waitFor();
    }
    await ctx.close();
  }
}finally{await browser.close();}

