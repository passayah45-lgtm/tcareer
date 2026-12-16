import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = new URL(process.env.STAGE1A_ORIGIN);
assert.ok(["localhost", "127.0.0.1"].includes(base.hostname));
const statusUrl = new URL("/api/v1/verification/my-status/", base).href;
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const width of [1280, 390]) {
    const context = await browser.newContext({
      viewport: { width, height: 844 }, isMobile: width === 390, hasTouch: width === 390,
    });
    const page = await context.newPage();
    let response = await page.goto(statusUrl);
    assert.equal(response.status(), 401);
    assert.deepEqual((await response.json()).errors, { detail: "Please sign in to continue." });
    await page.locator("body").getByText(/Please sign in to continue/).first().waitFor();
    await page.route(base.origin + "/**", route => route.continue({
      headers: { ...route.request().headers(), authorization: "Bearer " + process.env.STAGE1A_TOKEN },
    }));
    response = await page.reload();
    assert.equal(response.status(), 200);
    assert.deepEqual((await response.json()).data.data, { instructor: { status: "pending" } });
    response = await page.goto(new URL("/api/v1/verification/staff/queue/", base).href);
    assert.equal(response.status(), 403);
    assert.deepEqual((await response.json()).errors, { detail: "Access restricted. You do not have permission to do this." });
    const body = await page.locator("body").innerText();
    assert.doesNotMatch(body, /request_id|trust_score|staff_notes|traceback|permission_denied/i);
    await context.close();
    console.log("Verified signed-out, applicant and staff-denial JSON in Chrome at width", width);
  }
} finally {
  await browser.close();
}
