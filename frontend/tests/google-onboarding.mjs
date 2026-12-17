// Substitute only the GIS callback in this browser. Django verifies each test signature.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";
import { previewOrigin } from "./local-origin.mjs";

const origin = previewOrigin(process.env.TEST_LOCAL_ORIGIN);
const testAPI = new URL(process.env.TCAREER_TEST_API);
assert.ok(["localhost", "127.0.0.1"].includes(testAPI.hostname) && testAPI.protocol === "http:");
const credentials = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({channel:"chrome"});

try {
  for (const [role, label, destination] of [
    ["student", "Student", "/onboarding"],
    ["instructor", "Instructor", "/instructor/dashboard"],
    ["recruiter", "Organisation", "/recruiter/dashboard"],
  ]) {
    for (const register of [true, false]) {
      const page = await browser.newPage({viewport: {width:1280, height:600}, locale:"fr-FR"});
      page.setDefaultTimeout(10000);
      await page.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.href === "https://accounts.google.com/gsi/client?hl=en") {
          return route.fulfill({contentType:"text/javascript", body:`
            window.google = { accounts: { id: {
              initialize(options) {
                if (this.callback) throw new Error("Google SDK initialized twice");
                this.callback = options.callback;
              },
              renderButton(target, {state, locale}) {
                if (locale !== "en") throw new Error("English interface needs an English Google button");
                const button = document.createElement("button");
                button.style.height = "40px";
                button.textContent = "Test Google callback";
                button.onclick = () => this.callback({state, credential: ${JSON.stringify(credentials[role])}});
                if (!this.firstClick) this.firstClick = button.onclick;
                target.appendChild(button);
              }
            } } };
          `});
        }
        if (url.origin !== origin) return route.abort();
        if (!url.pathname.startsWith("/api/v1/")) return route.continue();
        url.host = testAPI.host;
        const response = await route.fetch({url: url.href, maxRedirects:0}).catch(() => null);
        if (!response) return route.abort();
        return route.fulfill({response});
      });
      await page.goto(origin + "/login");
      await page.getByText("Test Google callback").waitFor();
      const fitsHeight = () => page.evaluate(() => document.documentElement.scrollHeight <= innerHeight);
      assert.ok(await fitsHeight(), "Full login including registration link must fit a short laptop viewport");
      if (register) {
        await page.setViewportSize({width:1280, height:720});
        await page.getByRole("link", {name:"Create an account"}).click();
        await page.getByRole("radio", {name: label}).check();
        await page.getByText("Test Google callback").waitFor();
        assert.ok(await fitsHeight(), "Registration should fit at 1280x720");
        // The login button's late response must not register the current form.
        await page.evaluate(() => window.google.accounts.id.firstClick());
      }
      const submitted = page.waitForResponse(r => r.url() === origin + "/api/v1/auth/google/");
      await page.getByText("Test Google callback").click();
      const response = await submitted;
      assert.equal(response.status(), register ? 201 : 200);
      assert.equal(response.request().postDataJSON().role, register ? role : undefined);
      const target = register ? destination :
        role === "student" ? "/dashboard" : role === "instructor" ? destination : "/settings/notifications";
      await page.waitForURL(origin + target);
      if (role === "recruiter" && register) await page.getByText(/Ask your organisation administrator/).waitFor();
      console.log(label, register ? "new" : "returning", target);
      await page.unrouteAll({behavior:"wait"});
      await page.close();
    }
  }
} finally {
  await browser.close();
}
