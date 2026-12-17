// Run only against the disposable, same-origin local QA preview.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { chromium } from "playwright";
import { previewOrigin } from "./local-origin.mjs";

const origin = previewOrigin(process.env.TEST_LOCAL_ORIGIN);
const browser = await chromium.launch({channel: process.env.TEST_BROWSER || "chrome"});
const password = "Qa!" + randomUUID() + "7";
const email = () => "auth-" + randomUUID() + "@example.test";
const learner = email();

async function open(path, width, height = 850) {
  const page = await browser.newPage({ viewport: {width, height}, colorScheme: width === 390 ? "dark" : "light" });
  page.setDefaultTimeout(12000);
  await page.route(url => url.origin !== origin, route => route.abort());
  await page.goto(origin + path);
  await page.locator("h1").waitFor();
  await page.evaluate(() => document.fonts.ready);
  return page;
}

async function submit(page, action) {
  const result = page.waitForResponse(r => r.url() === origin + "/api/v1/auth/" + action + "/"
    && r.request().method() === "POST");
  await page.locator('button[type="submit"]').click();
  return result;
}

try {
  for (const width of [320, 390, 768, 1024, 1280, 1672]) {
    for (const path of ["/login", "/register"]) {
      const p = await open(path, width);
      assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path + " overflow " + width);
      assert.ok(await p.locator("img").evaluateAll(images => images.length > 0 && images.every(i => i.naturalWidth > 0)));
      await p.locator('button[type="submit"]').click();
      await p.getByRole("alert").first().waitFor();
      assert.equal(await p.evaluate(() => document.activeElement.name), path === "/login" ? "email" : "full_name");
      await p.getByRole("button", {name:"Show password", exact:true}).click();
      assert.equal(await p.locator('[name="password"]').getAttribute("type"), "text");
      await p.getByRole("button", {name:"Hide password", exact:true}).click();
      if (path === "/register") {
        const cards = p.getByRole("radio");
        assert.equal(await cards.count(), 3);
        assert.ok(await cards.first().isChecked());
        await cards.first().press("ArrowRight");
        assert.ok(await p.getByRole("radio", {name:"Instructor"}).isChecked());
        await cards.nth(1).press("ArrowRight");
        assert.ok(await p.getByRole("radio", {name:"Organisation"}).isChecked());
      }
      await p.close();
    }
    console.log("Responsive labels, validation, visibility and keyboard", width);
  }
  for (const [role, label, path] of [
    ["student", "Student", "/onboarding"],
    ["instructor", "Instructor", "/instructor/dashboard"],
    ["recruiter", "Organisation", "/recruiter/dashboard"],
  ]) {
    const p = await open("/register", 390);
    await p.locator("#full_name").fill("Sample Member");
    await p.locator("#email").fill(role === "student" ? learner : email());
    await p.locator("#password").fill(password);
    await p.locator("#password_confirm").fill("different");
    await p.getByRole("radio", { name: label }).check();
    await p.locator('button[type="submit"]').click();
    await p.getByText("Passwords do not match", {exact:true}).waitFor();
    await p.locator("#password_confirm").fill(password);
    const profile = p.waitForResponse(r => r.url() === origin + "/api/v1/auth/me/" && r.ok());
    const response = await submit(p, "register");
    assert.equal(response.status(), 201);
    assert.equal(response.request().postDataJSON().role, role);
    await p.waitForURL(origin + path);
    assert.equal((await (await profile).json()).data.role, role);
    console.log("Registration and redirect", label, path);
    await p.close();
  }
  for (const remember of [false, true]) {
    const p = await open("/login?next=%2Flanguage-learning", 1280);
    await p.locator("#login-email").fill(learner);
    await p.locator("#login-password").fill(password);
    await p.getByRole("checkbox", {name:"Remember me"}).setChecked(remember);
    assert.equal((await submit(p, "login")).status(), 200);
    await p.waitForURL(origin + "/language-learning");
    const session = (await p.context().cookies()).find(c => c.name === "tcareer_refresh");
    assert.ok(session?.httpOnly);
    assert.equal(session.expires > 0, remember);
    await p.reload();
    await p.waitForURL(origin + "/language-learning");
    console.log("Login and cookie persistence", remember);
    await p.close();
  }
  const page = await open("/login", 390);
  await page.getByRole("link", {name:"Forgot password?"}).click();
  await page.locator("#email").fill(email());
  assert.ok((await submit(page, "forgot-password")).ok());
  await page.getByText(/If an account exists/).waitFor();
  await page.goto(origin + "/reset-password");
  await page.getByText("Invalid reset link.").waitFor();
  await page.goto(origin + "/verify-email");
  await page.getByText("Invalid verification link.").waitFor();
  console.log("Recovery and verification states");
} finally {
  await browser.close();
}
