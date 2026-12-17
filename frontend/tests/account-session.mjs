import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { previewOrigin } from "./local-origin.mjs";
const {chromium} = createRequire(import.meta.url)("playwright");
const origin = previewOrigin("http://127.0.0.1:3000"), api = previewOrigin("http://127.0.0.1:8000") + "/api/v1";
const browser = await chromium.launch({channel:process.env.TCAREER_QA_BROWSER === "msedge" ? "msedge" : "chrome"});
try {
  for (const width of [1280,390]) {
    const ctx = await browser.newContext({viewport:{width,height:844},isMobile:width===390,hasTouch:width===390});
    try {
      await ctx.route(url=>![origin,new URL(api).origin].includes(url.origin),r=>r.abort());
      const page = await ctx.newPage();
      const button = (p,name) => p.getByRole("button",{name,exact:true});
      const account = (p,initials) => button(p,"Account and workspaces").filter({hasText:new RegExp("^"+initials+"$")});
      async function login(prefix) {
        const email = process.env[prefix+"_EMAIL"];
        assert.ok(email?.endsWith("@sprint2.example.test"));
        await page.goto(origin+"/login?next=/settings/notifications");
        await page.locator("input[name=email]").fill(email);
        await page.locator("input[name=password]").fill(process.env[prefix+"_PASSWORD"]);
        const accepted=page.waitForResponse(r=>r.url()===api+"/auth/login/");
        const preferences=page.waitForRequest(r=>r.url()===api+"/notifications/preferences/" && r.method()==="GET" && page.url().includes("/settings/notifications"));
        await button(page,"Sign in").click();
        const entry=await accepted;
        assert.equal(entry.status(),200);
        const authorization=await (await preferences).headerValue("authorization");
        assert.ok(authorization);
        const identity=await ctx.request.get(api+"/auth/me/", {headers:{Authorization:authorization}});
        assert.equal(identity.status(),200);
        const user=(await identity.json()).data;
        assert.equal(user.email,email);
        const initials=user.full_name.split(" ").map(n=>n[0]).join("").toUpperCase().slice(0,2);
        await page.waitForURL("**/settings/notifications");
        await account(page,initials).waitFor();
        return initials;
      }
      async function logout(initials) {
        await account(page,initials).click();
        await button(page,"Sign out").click();
      }
      const first=await login("FIRST");
      await page.route(api+"/auth/logout/",r=>r.abort(),{times:1});
      await logout(first);
      await page.getByRole("alert").filter({hasText:"couldn't confirm sign-out"}).waitFor();
      assert.equal(new URL(page.url()).pathname,"/settings/notifications");

      // Expire one read and hold the real rotated response while sign-out starts.
      await account(page,first).click();
      await page.getByRole("link",{name:"Privacy settings",exact:true}).first().click();
      await page.waitForURL("**/settings/privacy");
      const held=Promise.withResolvers(), release=Promise.withResolvers();
      let rotatedAccess;
      await page.route(api+"/notifications/preferences/",r=>r.fulfill({status:401,json:{detail:"Sign in again."}}),{times:1});
      await page.route(api+"/auth/token/refresh/",async r=>{
        const response=await r.fetch();
        if (response.ok()) rotatedAccess=(await response.json()).data.access;
        held.resolve(response.status());
        await release.promise;
        await r.fulfill({response});
      },{times:1});
      await account(page,first).click();
      await page.getByRole("link",{name:"Notification settings",exact:true}).first().click();
      try {
        assert.equal(await Promise.race([held.promise,page.waitForTimeout(15000).then(()=>0)]),200);
        await logout(first);
      } finally {release.resolve();}
      await page.waitForURL("**/login");
      assert.equal(typeof rotatedAccess,"string");
      const signedOutProfile=await ctx.request.get(api+"/auth/me/", {headers:{Authorization:"Bearer "+rotatedAccess}});
      assert.equal(signedOutProfile.status(),401);
      rotatedAccess=undefined;
      await page.goBack();
      await page.waitForFunction(()=>!document.cookie.includes("tcareer_csrf="));
      assert.equal(await account(page,first).count(),0);
      await page.goto(origin+"/settings/notifications");
      await page.getByText("Sign in to manage notification settings.").waitFor();
      await login("FIRST");
      const peer=await ctx.newPage();
      await peer.goto(origin+"/settings/notifications");
      await account(peer,first).waitFor();
      const second=await login("SECOND");
      assert.notEqual(first,second);
      await account(peer,second).waitFor();
      assert.equal(await account(peer,first).count(),0);
      await logout(second);
      await page.waitForURL("**/login");
      await peer.getByText("Sign in to manage notification settings.").waitFor();
      console.log(width+"px: interrupted logout, delayed refresh, logout, Back, account switching and second-tab isolation passed.");
    } finally {await ctx.close();}
  }
} finally {await browser.close();}
