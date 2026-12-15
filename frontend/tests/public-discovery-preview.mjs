// Read-only smoke check of the owner's preview, separate from disposable DB tests.
import { createRequire } from "node:module";
import { test } from "node:test";

const { chromium } = createRequire(import.meta.url)("playwright");
for (const width of [1280, 390]) {
  test(`Normal preview: missing certificate and empty catalogue at ${width}px`, async () => {
    const browser = await chromium.launch({ channel: "chrome" });
    try {
      const page = await browser.newPage({ viewport: { width, height: 844 }, isMobile: width === 390 });
      for (const [path, message] of [
        ["/verify/TC-QA-NOT-ISSUED", "No certificate was found with that number."],
        ["/courses?search=no-stage4a-match", "No courses match your search. Try different filters."],
      ]) {
        await page.goto("http://127.0.0.1:3000" + path);
        await page.getByText(message, { exact: true }).first().waitFor({ timeout: 6500 });
      }
    } finally {
      await browser.close();
    }
  });
}
