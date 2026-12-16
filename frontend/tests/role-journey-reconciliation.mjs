// Disposable Django live server only. Report observed behavior, not intended policy.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {verifyWorkspaceEvidence} from "./workspace-evidence.mjs";
import {localOrigin} from "./local-origin.mjs";

const accounts=JSON.parse(process.env.ROLE_AUDIT_USERS);
assert.ok(Object.values(accounts).every(([email])=>email.endsWith("@role-audit.example.test")));
const proxy=await localOrigin(process.env.TCAREER_CATALOGUE_QA==="1"?"http://127.0.0.1:3529":"http://127.0.0.1:3525",process.env.TCAREER_TEST_API);
const browser = await chromium.launch({channel:process.env.TCAREER_QA_BROWSER === "msedge" ? "msedge" : "chrome"});
const results={};
try {
  for(const [label,[email,password]] of Object.entries(accounts)){
    const ctx=await browser.newContext({viewport:{width:1280,height:840}});
    const result=results[label]={};
    let step="login";
    try{
      await ctx.route(u=>u.origin!==proxy.origin,r=>r.abort());
      const p=await ctx.newPage();
      p.setDefaultTimeout(10000);
      await p.goto(proxy.origin+"/login");
      await p.locator("#login-email").fill(email);
      await p.locator("#login-password").fill(password);
      const login=p.waitForResponse(r=>r.url().endsWith("/api/v1/auth/login/"));
      await p.getByRole("button",{name:"Sign in",exact:true}).click();
      const response=await login;
      assert.equal(response.status(),200);
      const signed=(await response.json()).data;
      assert.equal(signed.user.email,email);
      await p.waitForURL(u=>u.pathname!=="/login");
      result.landing=new URL(p.url()).pathname;
      const api=async path=>ctx.request.get(proxy.origin+"/api/v1/"+path,{headers:{Authorization:"Bearer "+signed.access}});
      const directory=await api("staff/workspaces/");
      assert.equal(directory.status(),200);
      const contract=(await directory.json()).data.navigation;
      assert.equal(result.landing,contract.home);
      assert.equal(contract.language_learner,label==="learner");
      assert.equal(!!contract.links["Course instructor"],["instructor","teacher","dual_review","dual_learner"].includes(label));
      assert.equal(!!contract.links["Language teaching"],!!contract.links["Course instructor"]);
      if(label==="teacher")assert.equal(result.landing,"/instructor/language-teaching/dashboard");
      if(label==="dual_learner")assert.equal(contract.links.Learning,"/courses");
      if(label==="dual_review")assert.equal(contract.links["LMS Review"],"/reviewer/dashboard");
      if(["author","editor","publisher"].includes(label))assert.equal(result.landing,"/language-learning/academic");
      if(["mentor","identity","finance","support_control"].includes(label))assert.equal(result.landing,"/settings/notifications");
      result.landingHeading=await p.locator("main h1").first().textContent({timeout:4000}).catch(()=>null);
      step="workspace";
      const header=p.getByRole("navigation",{name:"Workspace header",exact:true});
      const switcher=p.getByRole("navigation",{name:"Switch workspace"});
      async function checkMenu(){
        await switcher.waitFor();
        const pairs=await switcher.locator("a").evaluateAll(rows=>rows.map(a=>[a.textContent,a.getAttribute("href")]));
        assert.deepEqual(pairs,Object.entries(contract.links));
        assert.deepEqual(await header.locator("a").evaluateAll(
          rows=>rows.filter(a=>!a.closest('[aria-label="Switch workspace"]')).map(a=>a.pathname)
        ),[result.landing,result.landing,...(result.landing==="/instructor/dashboard"?["/instructor/courses"]:[]),"/settings/notifications","/settings/privacy"]);
        assert.equal(await header.locator("input").count(),0);
        assert.equal(await p.locator("footer").count(),0);
      }
      if(result.landing!=="/courses"){
        await header.getByTitle("Account and workspaces").click();
        for(const width of [1280,820,390])for(const theme of ["light","dark"]){
          await p.setViewportSize({width,height:860});
          await p.emulateMedia({colorScheme:theme});
          await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
          await checkMenu();
          assert(await header.evaluate(h=>h.scrollWidth<=window.innerWidth+1));
        }
        if(label==="publisher"){
          await switcher.evaluate(n=>n.append(Object.assign(document.createElement("a"),{href:"/dashboard",textContent:"Learning"})));
          await assert.rejects(checkMenu,{name:"AssertionError"});
          await switcher.locator("a").last().evaluate(a=>a.remove());
          await checkMenu();
          result.unrelatedLinkRejected=true;
        }
        await p.setViewportSize({width:1280,height:840});
      }
      step="learner route";
      const profile=await api("profiles/me/languages/en/");
      assert.equal(profile.status(),label==="learner"?200:403);
      await p.goto(proxy.origin+"/language-learning");
      if(label==="learner")await p.getByRole("heading",{name:"My English Learning Journey"}).waitFor();
      else{
        await p.getByRole("alert").filter({hasText:"Access restricted."}).waitFor();
        assert.equal(await p.getByText("My English Learning Journey").count(),0);
      }
      step="menu";
      // Use the global account menu in a shared location regardless of dashboard shell.
      await p.goto(proxy.origin+"/courses");
      const menu=p.getByTitle("Account and workspaces",{exact:true});
      await menu.click();
      const nav=p.getByRole("navigation",{name:"Switch workspace"});
      await nav.waitFor();
      result.menu=await nav.getByRole("link").allTextContents();
      assert.deepEqual(result.menu,Object.keys(contract.links));
      result.myCourses=await p.getByRole("link",{name:"My Courses",exact:true}).count();
      if(["reviewer","lead"].includes(label)){
        assert.equal(result.landing,"/reviewer/dashboard");
        assert.deepEqual(result.menu,["LMS Review"]);
        assert.equal(result.myCourses,0);
      }
      if(label==="member_admin" || label==="member_recruiter"){
        const key=label==="member_admin"?"Organization":"Recruiting";
        const tenantData=p.waitForResponse(r=>r.status()===200 && (key==="Organization"?
          /\/enterprise\/dashboard\/$/.test(r.url()):/\/jobs\/organizations\/[^/]+\/dashboard\/$/.test(r.url())));
        await nav.getByRole("link",{name:key,exact:true}).click();
        const heading=p.getByRole("heading",{name:label==="member_admin"?"Organization admin access required":"Recruiter access required"});
        result.memberLinkDenied=await heading.waitFor({timeout:4000}).then(()=>true,()=>false);
        assert.equal(result.memberLinkDenied,false);
        await p.getByRole("heading",{name:/dashboard/i}).first().waitFor();
        await tenantData;
      }
      step="direct instructor";
      result.mineResponses=[];
      p.on("response",r=>{if(r.url().endsWith("/api/v1/courses/mine/"))result.mineResponses.push(r.status());});
      await p.goto(proxy.origin+"/instructor/dashboard");
      if(["instructor","teacher","dual_review","dual_learner"].includes(label)){
        await p.getByRole("heading",{name:"Instructor dashboard",exact:true}).waitFor();
      }else{await p.waitForURL(u=>u.pathname!=="/instructor/dashboard");}
      result.instructorPath=new URL(p.url()).pathname;
      step="direct reviewer";
      // Direct permission and visible route are separate assertions: a denied shell should not fetch a private dashboard.
      const review=await ctx.request.get(proxy.origin+"/api/v1/courses/reviewer/dashboard/",{headers:{Authorization:"Bearer "+signed.access}});
      await p.goto(proxy.origin+"/reviewer/dashboard");
      result.reviewDashboard=review.status();
      assert.equal(result.reviewDashboard,result.menu.includes("LMS Review")?200:403);
      if(result.reviewDashboard===200){await p.getByText("Total assignments",{exact:true}).waitFor();}
      else {await p.getByText("You do not have access to the reviewer workspace.").waitFor();}
      step="logout";
      await menu.click();
      const logout=p.waitForResponse(r=>r.url().endsWith("/api/v1/auth/logout/"));
      await p.getByRole("button",{name:"Sign out",exact:true}).click();
      result.logout=(await logout).status();
      assert.ok([200,204].includes(result.logout));
      await p.waitForURL(u=>u.pathname==="/login");
      result.refreshCookie=(await ctx.cookies()).some(c=>c.name==="tcareer_refresh");
      assert.equal(result.refreshCookie,false);
    }catch(err){result.failedAt=step;result.errorType=err.name;
      if(err.name==="AssertionError")console.log(label,step,err.message.slice(0,320));}
    finally{
      await ctx.close();
      await writeFile(join(process.env.TCAREER_EVIDENCE_DIR,"role-browser.json"),JSON.stringify(results,null,2));
      const group=Object.hasOwn(accounts,"dual_review")?"primary":"variants";
      await writeFile(join(process.env.TCAREER_EVIDENCE_DIR,`role-browser-${group}.json`),JSON.stringify(results,null,2));
      console.info(label,result.failedAt||"journey completed");
    }
  }
  assert.deepEqual(Object.entries(results).filter(([,r])=>r.failedAt).map(([name])=>name),[]);
  verifyWorkspaceEvidence(results,Object.hasOwn(accounts,"dual_review"));
} finally {await browser.close();await proxy.close();}
