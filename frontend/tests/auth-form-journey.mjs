import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { join } from "node:path";
import { localOrigin } from "./local-origin.mjs";

// Use real Django auth endpoints on the disposable test server, not the token fixture.
export async function testAuthForms(browser, origin, live, mode, width = 1280) {
  assert.ok(["localhost", "127.0.0.1"].includes(new URL(live).hostname));
  assert.ok(["login", "register"].includes(mode));
  const email = mode === "login" ? process.env.TCAREER_TEST_EMAIL : "compat-" + randomUUID() + "@example.test";
  const password = mode === "login" ? process.env.TCAREER_TEST_PASSWORD : "Qa" + randomUUID() + "7!";
    const proxy = await localOrigin(origin, live, true);
    origin = proxy.origin;
    const page = await browser.newPage({viewport: {width, height: 850}, hasTouch:width < 600, isMobile:width < 600});
    try {
      await page.context().route(url => url.origin !== origin, r => r.abort());
      let submissions = 0;
      const endpoint = "/api/v1/auth/" + mode + "/";
      page.on("request", req => {
        if (req.url() === origin + endpoint && req.method() === "POST") submissions++;
      });
      page.on("response", res => {
        const url = new URL(res.url());
        if (url.pathname.startsWith("/api/v1/auth/")) console.info("Auth check", url.pathname, res.status());
      });
      await page.goto(origin + "/" + mode + "?next=/language-learning");
      const button = page.getByRole("button", { name: mode === "register" ? "Create account" : "Sign in", exact: true });
      await page.locator('input[name="email"]').fill(email);
      if (mode === "register") {
        await page.locator('input[name="full_name"]').fill("Compatibility Learner");
        await page.locator('input[name="password"]').fill(password);
        await page.locator('input[name="password_confirm"]').fill("mismatch");
        await button.click();
        await page.getByText("Passwords do not match", {exact:true}).waitFor();
        await page.locator('input[name="password_confirm"]').fill(password);
      } else {
        await button.click();
        await page.getByText("Password is required", {exact:true}).waitFor();
        await page.locator('input[name="password"]').fill(password);
      }
      assert.equal(submissions, 0);
      const accepted = page.waitForResponse(res => new URL(res.url()).pathname === endpoint);
      await button.click();
      assert.ok((await accepted).ok(), mode + " must be accepted by Django");
      await page.waitForURL("**/language-learning");
      await page.getByLabel("Learning goal").waitFor({timeout: 12000}).catch(() => {
        throw new Error(mode + ": learner profile unavailable at " + new URL(page.url()).pathname);
      });
      assert.equal(submissions, 1);
      if (mode === "register") {
        const cookies = await page.context().cookies();
        const refresh = cookies.find(c => c.name === "tcareer_refresh");
        assert.ok(refresh, "Chrome must store the refresh cookie");
        assert.equal(refresh.httpOnly, true);
        assert.equal(refresh.sameSite, "Lax");
        assert.equal(refresh.domain, "127.0.0.1");
        assert.equal(refresh.path, "/api/v1/auth/");
        assert.ok(cookies.some(c => c.name === "tcareer_csrf" && c.path === "/" && !c.httpOnly));
        const denied = await page.evaluate(async () => (await fetch("/api/v1/auth/token/refresh/", {
          method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
        })).status);
        assert.equal(denied, 403, "Cookie-backed refresh must reject a missing CSRF header");
        const reauthenticate = async () => {
          await page.getByRole("button", {name: "Account and workspaces", exact: true}).filter({hasText:/^CL$/}).click();
          const loggedOut = page.waitForResponse(r => new URL(r.url()).pathname === "/api/v1/auth/logout/");
          await page.getByRole("button", {name: "Sign out", exact: true}).click();
          assert.equal((await loggedOut).status(), 204);
          await page.waitForURL(origin + "/login");
          await page.getByRole("heading", {name: "Welcome back"}).waitFor().catch(async err => {
            const state = await page.evaluate(() => ({
              path: location.pathname, ready: document.readyState, visibility: document.documentElement.style.visibility,
              loading: document.body.textContent.includes("Checking your session..."),
              emailField: Boolean(document.querySelector("input[name=email]")),
              signedOut: localStorage.getItem("tcareer.session-change")?.startsWith("out:") === true,
            }));
            console.info("Post-logout state", width, state);
            throw err;
          });
          await page.locator('input[name="email"]').fill(email);
          await page.locator('input[name="password"]').fill(password);
          let bootstrapRefreshes = 0;
          const countRefresh = req => { if (req.url() === origin + "/api/v1/auth/token/refresh/") bootstrapRefreshes++; };
          page.on("request", countRefresh);
          await page.getByRole("button", {name: "Sign in", exact: true}).click();
          await page.waitForURL(origin + "/dashboard");
          assert.equal(bootstrapRefreshes, 0, "Fresh login must not start a second rotation on the dashboard");
          page.off("request", countRefresh);
          await page.goto(origin + "/language-learning");
          await page.getByLabel("Learning goal").waitFor();
        };
        await reauthenticate();
        await page.getByRole("heading", {name:"My English Learning Journey", exact:true}).waitFor();
        const currentLevel = page.getByRole("combobox", {name:"Current English level", description:"Self-reported, not a placement result."});
        await currentLevel.selectOption("A2");
        const reading = page.getByRole("group", {name:"Skills to improve"}).getByLabel("Reading", {exact:true});
        const individual = page.getByRole("group", {name:"Learning preferences"}).getByLabel("One-to-one", {exact:true});
        await reading.check();
        await individual.check();
        await page.getByLabel("Learning goal").selectOption("interviews");
        await page.getByLabel("Target level").selectOption("B2");
        await page.getByLabel("Preferred study schedule").fill("New learner " + width);
        const country = page.getByRole("combobox", {name:"Country or territory"});
        const zone = page.getByLabel("City or region");
        const changeZone = page.getByRole("button", {name:"Change timezone"});
        const saveZone = async label => {
          await page.getByRole("button", {name:"Save preferences"}).click();
          await page.getByRole("status").filter({hasText:"Your learning preferences are saved."}).waitFor();
          await page.reload();
          await page.getByText(label, {exact:true}).waitFor();
        };
        await country.fill("Guinea");
        await country.press("Enter");
        assert.equal(await zone.inputValue(),"Africa/Conakry");
        await saveZone("Conakry, Guinea");
        await changeZone.click();
        assert.ok(await country.evaluate(el => document.activeElement === el));
        await country.fill("United States");
        const us = page.getByRole("option",{name:"United States",exact:true});
        if (width < 600) await us.tap(); else await us.click();
        assert.equal(await zone.inputValue(),"");
        assert.ok(await zone.evaluate(el => el.validity.valueMissing));
        await zone.selectOption({label:"New York"});
        await page.getByRole("button",{name:"Keep saved timezone"}).click();
        assert.ok(await changeZone.evaluate(el => document.activeElement === el));
        await page.getByText("Conakry, Guinea",{exact:true}).waitFor();
        await changeZone.click();
        await country.fill("United States");
        await country.press("Enter");
        await zone.selectOption({label:"New York"});
        await saveZone("New York, United States");
        await changeZone.click();
        await country.fill("India");
        await country.press("Enter");
        assert.equal(await zone.inputValue(),"Asia/Kolkata");
        await page.getByRole("button", { name: "Save preferences" }).click();
        await page.getByRole("status").filter({hasText: "Your learning preferences are saved."}).waitFor();
        await reauthenticate();
        assert.equal(await page.getByLabel("Preferred study schedule").inputValue(), "New learner " + width);
        assert.equal(await currentLevel.inputValue(), "A2");
        assert.equal(await page.getByLabel("Target level").inputValue(), "B2");
        assert.equal(await page.getByLabel("Learning goal").inputValue(), "interviews");
        await page.getByText("Kolkata, India",{exact:true}).waitFor();
        assert.ok(await reading.isChecked());
        assert.ok(await individual.isChecked());
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        if (process.env.TCAREER_TEST_SCREENSHOTS) {
          await page.screenshot({path:join(process.env.TCAREER_TEST_SCREENSHOTS, "learner-journey-" + width + ".png"), fullPage:true});
        }
        for (const [name,path] of [["Find an English Teacher","teachers"],["English placement","placement"],["My placement results","placement/history"]]) {
          await page.getByRole("link", {name,exact:true}).click();
          await page.waitForURL(origin + "/language-learning/" + path);
          await page.goBack();
          await page.getByLabel("Learning goal").waitFor();
        }
      }
    } finally {
      await page.close();
      await proxy.close();
    }
}
