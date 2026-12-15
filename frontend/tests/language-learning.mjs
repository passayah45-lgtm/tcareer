// Run after a production build with Playwright and Chrome available.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { testAuthForms } from "./auth-form-journey.mjs";
import { englishPilot } from "./english-pilot.mjs";
import { localOrigin } from "./local-origin.mjs";
const require = createRequire(import.meta.url);
const { chromium } = await import(pathToFileURL(require.resolve("playwright")).href).then(m => m.default ?? m);

test("language profile recovery and persistence on desktop and mobile", { timeout: 90000 }, async () => {
  const port = Number(process.env.TCAREER_BROWSER_PORT ?? 3419);
  const origin = "http://127.0.0.1:" + port;
  const server = spawn(process.execPath, [require.resolve("next/dist/bin/next"), "start", "-H", "127.0.0.1", "-p", String(port)], { stdio: "ignore", cwd: process.env.TCAREER_TEST_BUILD_DIR || process.cwd() });
  let browser;
  try {
    for (let i = 0; i < 50; i++) {
      if (server.exitCode !== null) throw Error("Test frontend did not start");
      if ((await fetch(origin + "/language-learning").catch(() => null))?.ok) break;
      await new Promise(r => setTimeout(r, 200));
    }
    const previewTest = process.env.TCAREER_TEST_AUTH_MODE;
    if (["teacher-reset-preview", "teacher-search-preview", "english-friendly-errors", "account-session", "trial-booking"].includes(previewTest)) {
      const proxy = await localOrigin(origin, process.env.TCAREER_TEST_API, previewTest === "account-session");
      try {
        const env = {...process.env, TEST_LOCAL_ORIGIN: proxy.origin};
        delete env.NODE_TEST_CONTEXT;
        const check = spawn(process.execPath, ["--test", "--test-concurrency=1", "tests/" + previewTest + ".mjs"], {
          env, stdio: ["ignore", "pipe", "inherit"],
        });
        let output = "";
        check.stdout.on("data", bytes => { output += bytes; process.stdout.write(bytes); });
        const [status] = await once(check, "exit");
        assert.equal(status, 0);
        const count = previewTest === "teacher-search-preview" ? 3 : previewTest === "teacher-reset-preview" ? 4 : previewTest === "trial-booking" ? 2 : 1;
        assert.ok(output.includes("# pass " + count + "\n"), "All expected Chrome checks must execute");
      } finally { await proxy.close(); }
      return;
    }
    browser = await chromium.launch({ channel: "chrome", headless: true });
    if (["english-pilot","empty-directory","specialties","sorted-pages","teacher-decisions","teacher-corrections"].includes(process.env.TCAREER_TEST_AUTH_MODE)) {
      const proxy = await localOrigin(origin, process.env.TCAREER_TEST_API);
      try { await englishPilot(browser,proxy.origin,process.env.TCAREER_TEST_AUTH_MODE); }
      finally { await proxy.close(); }
      return;
    }
    if (process.env.TCAREER_TEST_AUTH_MODE === "register") {
      for (const width of [1280, 390]) {
        await testAuthForms(browser, origin, process.env.TCAREER_TEST_API, "register", width);
      }
      return;
    }
    const testTokens = (process.env.TCAREER_TEST_REFRESH ?? "").split(",");
    for (const width of [1280, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 850 } });
      const live = process.env.TCAREER_TEST_API;
      if (live && new URL(live).hostname !== "localhost" && new URL(live).hostname !== "127.0.0.1") throw Error("Local test API required");
      let saved = null;
      let fail = true;
      let bootstrapSession = true;
      const ref = "a".repeat(32);
      await page.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (!url.pathname.includes("/api/v1/")) return url.origin === origin ? route.continue() : route.abort();
        if (live) {
          const options = {url: live + url.pathname};
          if (fail && url.pathname.endsWith("/languages/en/") && route.request().method() === "PUT") {
            // Simulate a stale client catalogue; the real Django validator must reject the key.
            options.data = {...route.request().postDataJSON(), timezone:"Africa/Guinea"};
            fail = false;
          }
          if (url.pathname.endsWith("/auth/token/refresh/")) {
            if (bootstrapSession) {
              options.data = {refresh: testTokens.shift()};
              bootstrapSession = false;
            } else {
              assert.equal(url.origin, origin, "Build browser-test fixtures with NEXT_PUBLIC_API_URL=/api/v1");
              assert.ok(route.request().headers()["x-csrftoken"], "Cookie refresh needs the browser CSRF header");
            }
          }
          const response = await route.fetch(options).catch(() => {
            throw new Error("Local test API unavailable: " + route.request().method() + " " + url.pathname);
          });
          if (!response.ok()) {
            const info = (await response.json().catch(() => null))?.errors;
            console.info("Local API check", width, route.request().method(), url.pathname, response.status(),
              String(info?.code ?? "unknown").slice(0, 48), response.headers()["x-request-id"] ?? "no-reference");
          }
          return route.fulfill({response});
        }
        let data = {};
        if (url.pathname.endsWith("/auth/token/refresh/")) data = { access: "test-token" };
        if (url.pathname.endsWith("/auth/me/")) data = { id: "1", full_name: "Test Learner", role: "student" };
        if (url.pathname.endsWith("/staff/workspaces/")) data = {
          workspaces:{Learning:"/dashboard"},dashboard_organizations:{Organization:[],Recruiting:[]},
          navigation:{home:"/dashboard",links:{Learning:"/dashboard"},language_learner:true,personal:true,
            manage_languages:false,languages:{},tenants:{Organization:[],Recruiting:[],jobs:[],import:[]}}
        };
        if (url.pathname.endsWith("/languages/en/")) {
          if (route.request().method() === "PUT") {
            if (fail) {
              fail = false;
              return route.fulfill({status: 500, json: { errors: {detail: "private-diagnostic", request_id: ref} }});
            }
            saved = route.request().postDataJSON();
          }
          data = {profile: saved, language: {code: "en", name: "English"}, options: {levels: ["B2"], skills: ["reading"], preferences: ["individual"], goals: ["interviews"]}};
        }
        return route.fulfill({json: {success: true, data}});
      });
      await page.goto(origin + "/language-learning");
      await page.getByLabel("Learning goal").selectOption("interviews");
      await page.getByLabel("Target level").selectOption("B2");
      await page.getByLabel("Preferred study schedule").fill("Tuesday evenings");
      const changeZone = page.getByRole("button", {name:"Change timezone"});
      if (await changeZone.isVisible()) await changeZone.click();
      const country = page.getByRole("combobox", {name:"Country or territory"});
      await country.fill("India");
      await country.press("Enter");
      const zone = page.getByLabel("City or region");
      assert.equal(await zone.inputValue(), "Asia/Kolkata");
      await zone.focus();
      const saveButton = page.getByRole("button", { name: "Save preferences" });
      await page.keyboard.press("Tab");
      if (await page.getByRole("button", {name:"Keep saved timezone"}).isVisible()) await page.keyboard.press("Tab");
      assert.ok(await saveButton.evaluate(el => document.activeElement === el));
      assert.ok(await page.locator("form").filter({has: saveButton}).evaluate(el =>
        el.scrollWidth <= el.clientWidth + 1 && el.getBoundingClientRect().right <= window.innerWidth + 1));
      await page.keyboard.press("Enter");
      if (live) {
        await page.getByRole("alert").filter({hasText:"Choose a valid city or region for your study timezone."}).waitFor();
      } else {
        await page.getByRole("alert").filter({hasText:"Something went wrong. Please try again later."}).waitFor();
        assert.equal(await page.getByText(ref,{exact:false}).count(),0);
      }
      assert.equal(await page.getByText("private-diagnostic").count(), 0);
      assert.equal(saved, null);
      await page.getByRole("button", { name: "Save preferences" }).click();
      await page.getByRole("status").filter({hasText: "Your learning preferences are saved."}).waitFor();
      await page.reload();
      await page.getByLabel("Preferred study schedule").waitFor();
      assert.equal(await page.getByLabel("Preferred study schedule").inputValue(), "Tuesday evenings");
      if (!live && width === 1280) {
        await page.goto(origin + "/onboarding");
        await page.getByRole("button", {name: /Backend Developer/}).click();
        await page.getByRole("button", {name: "Continue"}).click();
        await page.route("**/tracks/backend-developer/enroll/", route => route.fulfill({status: 503, json: {}}), {times: 1});
        await page.getByRole("button", {name: "Start learning"}).click();
        await page.getByRole("alert").filter({hasText: "Please try again"}).waitFor();
        assert.equal(await page.evaluate(() => localStorage.getItem("onboarding_completed")), null);
        await page.getByRole("button", {name: "Start learning"}).click();
        await page.waitForURL("**/dashboard");
        assert.equal(await page.evaluate(() => localStorage.getItem("onboarding_completed")), "true");
      }
      await page.close();
    }
    if (process.env.TCAREER_TEST_API) await testAuthForms(browser, origin, process.env.TCAREER_TEST_API, "login");
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null) {
      const exited = once(server, "exit");
      server.kill();
      await exited;
    }
  }
});
