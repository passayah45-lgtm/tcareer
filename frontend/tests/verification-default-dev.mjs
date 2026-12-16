// Opt-in acceptance check against the normal local app. No API substitution or fixtures.
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const frontend = "http://127.0.0.1:3000";
const backend = "http://127.0.0.1:8000";
const workspace = "/instructor/language-teaching";
const prefix = "/api/v1/";
const email = process.env.TCAREER_TEST_EMAIL;
const password = process.env.TCAREER_TEST_PASSWORD;
assert.ok(email === "workspace@sprint2.example.test" && password, "Use the private local workspace demo handoff.");

async function probe(page, origin, endpoint, authorization) {
  return page.evaluate(async ({ url, authorization }) => {
    const response = await fetch(url, {
      headers: authorization ? { Authorization: authorization } : {},
      credentials: "include", cache: "no-store", redirect: "error",
    });
    const { errors, data } = await response.json();
    // Only return the keys, not any unexpected private values, on a successful read.
    return {
      status: response.status, cache: response.headers.get("cache-control"),
      errorKeys: Object.keys(errors), detail: errors.detail,
      profiles: Object.keys(data?.data ?? {}),
      instructorFields: Object.keys(data?.data?.instructor ?? {}),
      hasStatus: typeof data?.data?.instructor?.status === "string", nullData: data === null,
    };
  }, { url: origin + prefix + endpoint, authorization });
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const width of [1280, 390]) {
    const context = await browser.newContext({
      viewport: { width, height: 844 }, isMobile: width === 390, hasTouch: width === 390,
    });
    try {
      const page = await context.newPage();
      // Restrict the test login to the expected loopback services; never replace a response.
      await page.route("**/*", route => [frontend, backend].includes(new URL(route.request().url()).origin)
        ? route.continue() : route.abort());
      await page.goto(frontend + workspace);
      const signIn = page.getByRole("link", { name: "Sign in to continue", exact: true });
      await signIn.waitFor();
      const out = await probe(page, backend, "verification/my-status/");
      assert.equal(out.status, 401);
      assert.deepEqual(out.errorKeys, ["detail"]);
      assert.equal(out.detail, "Please sign in to continue.");
      assert.ok(out.nullData);
      await signIn.click();
      await page.locator('input[name="email"]').fill(email);
      await page.locator('input[name="password"]').fill(password);
      const watched = path => page.waitForResponse(r => new URL(r.url()).pathname === prefix + path
        && r.request().method() !== "OPTIONS");
      const [login, offer] = await Promise.all([
        watched("auth/login/"), watched("english/teaching-offer/"),
        page.getByRole("button", { name: "Sign in", exact: true }).click(),
      ]);
      assert.equal(login.status(), 200);
      assert.equal(offer.status(), 200);
      assert.equal(new URL(login.url()).origin, backend);
      const apiOrigin = new URL(offer.url()).origin;
      assert.equal(apiOrigin, backend);
      await page.getByRole("heading", { name: "My English teaching offer" }).waitFor();
      await page.getByLabel("Public teaching name").waitFor();
      const authorization = await offer.request().headerValue("authorization");
      assert.ok(authorization?.startsWith("Bearer "), "Actual workspace request must be authenticated.");
      const own = await probe(page, apiOrigin, "verification/my-status/", authorization);
      assert.equal(own.status, 200);
      assert.deepEqual(own.profiles, ["instructor"]);
      assert.deepEqual(own.instructorFields, ["status"]);
      assert.ok(own.hasStatus);
      assert.match(own.cache, /no-store/);
      const staff = await probe(page, apiOrigin, "verification/staff/queue/", authorization);
      assert.equal(staff.status, 403);
      assert.deepEqual(staff.errorKeys, ["detail"]);
      assert.equal(staff.detail, "Access restricted. You do not have permission to do this.");
      assert.ok(staff.nullData);
      console.log(width + "px: real frontend login and workspace read; signed-out 401, own status only, staff denied.");
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
