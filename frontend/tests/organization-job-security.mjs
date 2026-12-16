import assert from "node:assert/strict";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");
const origin = "http://127.0.0.1:3000", api = "http://127.0.0.1:8000";
const org = process.env.TCAREER_QA_ORG;
assert.ok(/^[a-f0-9-]{36}$/.test(org ?? ""));
assert.ok(process.env.TCAREER_TEST_EMAIL?.endsWith("@sprint2.example.test"));
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const width of [1280, 390]) {
    const context = await browser.newContext({ viewport: { width, height: 844 }, isMobile: width === 390, hasTouch: width === 390 });
    try {
      const page = await context.newPage();
      await page.route("**/*", route => [origin, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
      await page.goto(origin + "/login");
      await page.locator('[name="email"]').fill(process.env.TCAREER_TEST_EMAIL);
      await page.locator('[name="password"]').fill(process.env.TCAREER_TEST_PASSWORD);
      const button = name => page.getByRole("button", { name, exact: true });
      await button("Sign in").click();
      await page.waitForURL(url => url.pathname !== "/login");
      await page.goto(origin + "/organization/import?org=" + org);
      await page.getByText("Stage 1B Import and Export Preview", { exact: true }).first().waitFor();
      await page.getByRole("button", { name: /couldn't confirm the import outcome/ }).first().waitFor();
      await page.getByRole("button", { name: /Some rows were imported/ }).first().click();
      await page.getByText(/Row 3.*cohort_name/).waitFor();
      const file = page.waitForEvent("download");
      await button("Download errors").click();
      const stream = await (await file).createReadStream();
      const chunks = [];
      for await (const chunk of stream) chunks.push(chunk);
      assert.match(Buffer.concat(chunks).toString(), /Choose a cohort and member from this organization/);
      await page.getByLabel("Import type").selectOption("departments");
      await page.getByLabel("CSV", { exact: true }).fill("description\nTest");
      await button("Preview").click();
      await page.getByText(/Add the name column/).waitFor();
      await page.getByLabel("CSV", { exact: true }).fill('name\n"unfinished');
      const validation = page.waitForResponse(r => r.url() === api + "/api/v1/organizations/" + org + "/enterprise/imports/" && r.request().method() === "POST");
      await button("Preview").click();
      const feedback = (await (await validation).json()).data;
      assert.equal(feedback.status, "failed_validation");
      assert.equal(feedback.error_report[0].row, 2);
      assert.match(feedback.error_report[0].message, /quotation marks/);
      await page.getByText(feedback.error_report[0].message, { exact: false }).first().waitFor();
      await page.getByLabel("CSV", { exact: true }).fill("name\nStage 1B browser department");
      const commit = async () => {
        const response = page.waitForResponse(r => r.url() === api + "/api/v1/organizations/" + org + "/enterprise/imports/" && r.request().method() === "POST");
        await button("Commit import").click();
        const result = await response;
        assert.equal(result.status(), 201);
        return (await result.json()).data.id;
      };
      assert.equal(await commit(), await commit());
      assert.doesNotMatch(await page.locator("#main-content").innerText(), /private-qa-diagnostic|source_content|request_id/);
      await page.goto(origin + "/organization/export?org=" + org);
      const download = page.waitForEvent("download");
      await button("Download").first().click();
      assert.equal(await (await download).failure(), null);
      console.log(width + "px: historical failure, partial result, error CSV, validation, duplicate commit, export download passed.");
    } finally { await context.close(); }
  }
} finally { await browser.close(); }
