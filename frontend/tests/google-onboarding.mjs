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

async function routeLocal(route) {
  const url = new URL(route.request().url());
  if (url.origin !== origin) return route.abort();
  if (!url.pathname.startsWith("/api/v1/")) return route.continue();
  url.host = testAPI.host;
  const response = await route.fetch({url: url.href, maxRedirects:0}).catch(() => null);
  if (!response) return route.abort();
  return route.fulfill({response});
}

async function chooseRegistrationEmails() {
  const page = await browser.newPage({viewport: {width:1280, height:720}});
  page.setDefaultTimeout(10000);
  await page.route("**/*", routeLocal);
  await page.goto(origin + "/login");
  await page.locator("[name=email]").fill(credentials.founder.email);
  await page.locator("[name=password]").fill(credentials.founder.password);
  await page.getByRole("button", {name:"Sign in", exact:true}).click();
  await page.waitForURL(origin + "/platform/dashboard");
  const heading = page.getByRole("heading", {name:"Registration emails"});
  await heading.waitFor();
  const option = name => page.getByRole("checkbox", {name, exact:true});
  for (const name of ["Students", "Instructors", "Organisations"]) {
    assert.equal(await option(name).isChecked(), false);
  }
  // A withdrawn choice, an active choice and an untouched default.
  for (const [name, enabled] of [["Students", true], ["Students", false], ["Instructors", true]]) {
    await option(name).press("Space");
    await page.getByText(name + (enabled ? ": emails enabled." : ": emails paused."), {exact:true}).waitFor();
    assert.equal(await option(name).isChecked(), enabled);
  }
  await page.reload();
  await heading.waitFor();
  assert.ok(await option("Instructors").isChecked());
  assert.ok(!(await option("Students").isChecked()));
  await page.unrouteAll({behavior:"wait"});
  await page.close();
}

async function checkInstructor(page, register) {
  if (register) {
    const shortcuts = page.getByRole("navigation", {name:"Instructor shortcuts"});
    await shortcuts.getByRole("link", {name:"English teaching offer"}).click();
  } else {
    await page.getByRole("link", {name:"Manage availability", exact:true}).waitFor();
    await page.getByRole("link", {name:"Teaching offer", exact:true}).click();
  }
  const application = page.getByRole("region", {name:"Your application"});
  const request = application.getByRole("button", {name:"Request instructor verification"});
  if (register) {
    await page.locator("#offer-public-name").fill("Trial instructor");
    await page.locator("#offer-biography").fill("English speaking practice");
    await page.getByRole("spinbutton", {name:/Years of teaching experience/}).fill("2");
    await page.locator("#offer-qualifications").fill("Test qualification");
    await page.getByRole("checkbox", {name:/B1/}).check();
    await page.getByRole("checkbox", {name:/Conversational English/}).check();
    await page.getByRole("checkbox", {name:/Opt in to public English teacher discovery/}).check();
    await page.getByRole("button", {name:"Submit application", exact:true}).click();
    await request.waitFor();
    assert.ok(await request.evaluate(el => {
      const rect = el.getBoundingClientRect();
      return rect.left >= 0 && rect.right <= innerWidth;
    }), "Verification button must fit mobile width");
    const submitted = page.waitForResponse(r =>
      r.url() === origin + "/api/v1/verification/submit/" && r.request().method() === "POST");
    await request.press("Enter");
    assert.equal((await submitted).status(), 201);
  }
  await application.getByText(/Submitted for review/).waitFor();
  assert.equal(await request.count(), 0);
  assert.equal(await page.getByRole("button", {name:"Publish approved offer"}).count(), 0);
}

async function bookFreeTrial(page, offer) {
  assert.match(offer, /^[a-f0-9-]{36}$/);
  await page.setViewportSize({width:390, height:844});
  await page.goto(origin + "/language-learning/teachers/" + offer);
  await page.getByRole("link", {name:"Check availability"}).click();
  await page.getByRole("group", {name:/^Preview times for /}).getByRole("button").first().click();
  await page.getByRole("button", {name:"Review free trial"}).click();
  await page.getByRole("heading", {name:"Review your free trial"}).waitFor();
  await page.getByText(/Free Trial.*0 USD/).waitFor();
  const confirmation = page.waitForResponse(r =>
    r.url().startsWith(origin + "/api/v1/english/trial-bookings/requests/") && r.request().method() === "POST");
  await page.getByRole("button", {name:"Confirm free trial"}).click();
  assert.equal((await confirmation).status(), 201);
  await page.getByRole("heading", {name:"Your trial lesson is confirmed."}).waitFor();
}

try {
  const student = ["student", "Student", "/onboarding"];
  const journeys = credentials.offer ? [student] : [
    student,
    ["instructor", "Instructor", "/instructor/dashboard"],
    ["recruiter", "Organisation", "/recruiter/dashboard"],
  ];
  if (!credentials.offer) await chooseRegistrationEmails();
  for (const [role, label, destination] of journeys) {
    for (const register of credentials.offer ? [false] : [true, false]) {
      const page = await browser.newPage({viewport: {width:1280, height:600}, locale:"fr-FR", timezoneId:"Asia/Kolkata"});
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
        return routeLocal(route);
      });
      await page.goto(origin + "/login");
      await page.getByText("Test Google callback").waitFor();
      const fitsHeight = () => page.evaluate(() => document.documentElement.scrollHeight <= innerHeight);
      assert.ok(await fitsHeight(), "Full login including registration link must fit a short laptop viewport");
      if (register && role !== "instructor") {
        await page.setViewportSize({width:1280, height:720});
        await page.getByRole("link", {name:"Create an account"}).click();
        // A role on the email form must not preselect a Google account type.
        await page.getByRole("radio", {name: "Instructor"}).check();
        await page.getByText("Test Google callback").waitFor();
        assert.ok(await fitsHeight(), "Registration should fit at 1280x720");
        // The login button's late response must not register the current form.
        await page.evaluate(() => window.google.accounts.id.firstClick());
      }
      const googleResponse = () => page.waitForResponse(r => r.url() === origin + "/api/v1/auth/google/");
      const begin = async () => {
        const submitted = googleResponse();
        await page.getByText("Test Google callback").click();
        const response = await submitted;
        assert.equal(response.status(), 200);
        assert.equal(response.request().postDataJSON().role, undefined);
        return (await response.json()).data;
      };
      const dialog = page.getByRole("dialog", {name:"I am joining as:"});
      const data = await begin();
      if (register) {
        assert.deepEqual(data, {role_required:true});
        await dialog.waitFor();
        const proceed = dialog.getByRole("button", {name:"Continue", exact:true});
        assert.equal(await dialog.getByRole("radio").count(), 3);
        assert.equal(await dialog.getByRole("radio", {checked:true}).count(), 0);
        assert.ok(await proceed.isDisabled());
        assert.ok(!(await page.context().cookies()).some(c => c.name === "tcareer_refresh"));
        assert.equal(await page.evaluate(() => localStorage.getItem("tcareer.session-change")), null);
        if (role === "instructor") {
          await page.setViewportSize({ width: 360, height: 640 });
          await dialog.getByRole("radio", {name:"Student"}).check();
          await dialog.getByRole("button", {name:"Cancel"}).click();
          await dialog.waitFor({state:"detached"});
          assert.deepEqual(await begin(), {role_required:true});
          await dialog.waitFor();
          assert.ok(await proceed.isDisabled());
          assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
          await dialog.getByRole("radio", {name:"Student"}).press("ArrowRight");
        } else {
          await dialog.getByRole("radio", {name:label}).check();
        }
        assert.ok(await dialog.getByRole("radio", {name:label}).isChecked());
        assert.ok(await proceed.isEnabled());
        const completed = googleResponse();
        await proceed.click();
        const result = await completed;
        assert.equal(result.status(), 201);
        assert.equal(result.request().postDataJSON().role, role);
        assert.equal((await result.json()).data.user.role, role);
      } else {
        assert.equal(data.created, false);
        assert.equal(data.user.role, role);
        assert.equal(await dialog.count(), 0);
      }
      const target = register ? destination :
        role === "student" ? "/dashboard" :
        role === "instructor" ? "/instructor/language-teaching/dashboard" : "/settings/notifications";
      await page.waitForURL(origin + target);
      if (credentials.offer) await bookFreeTrial(page, credentials.offer);
      if (role === "instructor") await checkInstructor(page, register);
      if (role === "recruiter" && register) await page.getByText(/Ask your organisation administrator/).waitFor();
      console.log(label, register ? "new" : "returning", target);
      await page.unrouteAll({behavior:"wait"});
      await page.close();
    }
  }
} finally {
  await browser.close();
}
