import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium} from "playwright";

const origin = "http://127.0.0.1:3526";
const accounts = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({channel:"chrome"});
try {
  for (const [role, [email, password]] of Object.entries(accounts)) {
    assert.equal(email, role+"@role-audit.example.test");
    const context = await browser.newContext();
    await context.route(u => u.origin !== origin, route => route.abort());
    const page = await context.newPage();
    page.setDefaultTimeout(12000);
    const entry = await page.goto(origin+"/login");
    assert.equal(entry.status(), 200);
    await page.locator("#login-email").fill(email);
    await page.locator("#login-password").fill(password);
    const login = page.waitForResponse(r => r.url() === origin+"/api/v1/auth/login/");
    await page.getByRole("button", {name:"Sign in", exact:true}).click();
    const result = await login;
    assert.equal(result.status(), 200);
    const session = (await result.json()).data;
    assert.equal(session.user.email, email);
    await page.waitForURL(origin+"/reviewer/dashboard");
    await page.getByText("Total assignments", {exact:true}).waitFor();
    await page.goto(origin+"/reviewer/queue");
    if (role === "lead") {
      await page.getByText("No review assignments", {exact:true}).waitFor();
      await page.goto(origin+"/reviewer/queue?filter=all");
    }
    await page.getByText("Giving directions", {exact:false}).first().waitFor();
    const denied = await context.request.get(origin+"/api/v1/courses/mine/", {
      headers:{Authorization:"Bearer "+session.access}, maxRedirects:0,
    });
    assert.equal(denied.status(), 403);
    console.log(role, "login, reviewer dashboard and queue passed; instructor access denied");
    await context.close();
  }
} finally {
  await browser.close();
}
