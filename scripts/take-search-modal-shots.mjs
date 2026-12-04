import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const MEDIA =
  "/cursor/stores/bc-f569bda4-6219-443c-b71b-28497edf6bf1/media";
const ART =
  "/cursor/stores/bc-f569bda4-6219-443c-b71b-28497edf6bf1/artifacts/tmp/search-modal";
const BASE = "http://127.0.0.1:8787";

mkdirSync(MEDIA, { recursive: true });
mkdirSync(ART, { recursive: true });

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(800);

const continueBtn = page.getByRole("button", { name: /Continue|Skip/i });
if (await continueBtn.count()) {
  await continueBtn.first().click();
  await page.waitForTimeout(900);
}

// Select pineapple so Recent + Projects are visible with paths.
const pineapple = page.getByRole("button", { name: /Pineapple Deploy Chat/i }).first();
if (await pineapple.count()) {
  await pineapple.click();
  await page.waitForTimeout(600);
}

await page.screenshot({
  path: `${MEDIA}/ui-search-modal-shell.png`,
  fullPage: false,
});
await page.screenshot({ path: `${ART}/shell.png`, fullPage: false });

// Open search modal (empty / browse state)
await page.getByRole("button", { name: /Search/i }).first().click();
await page.waitForSelector(".search-modal", { timeout: 5000 });
await page.waitForTimeout(400);
await page.screenshot({
  path: `${MEDIA}/ui-search-modal-empty.png`,
  fullPage: false,
});
await page.screenshot({ path: `${ART}/empty.png`, fullPage: false });

// Type query for live message search
await page.locator(".search-modal input[type='search']").fill("zebra");
await page.waitForTimeout(500);
await page.waitForSelector(".search-modal-row-snippet", { timeout: 5000 });
await page.waitForTimeout(300);
await page.screenshot({
  path: `${MEDIA}/ui-search-modal-results.png`,
  fullPage: false,
});
await page.screenshot({ path: `${ART}/results.png`, fullPage: false });

// Jump to first message hit
await page.locator(".search-modal-row").first().click();
await page.waitForTimeout(900);
await page.waitForSelector(".bubble.focus-hit", { timeout: 5000 }).catch(() => {});
await page.waitForTimeout(400);
await page.screenshot({
  path: `${MEDIA}/ui-search-modal-jump.png`,
  fullPage: false,
});
await page.screenshot({ path: `${ART}/jump.png`, fullPage: false });

await browser.close();
console.log("search modal screenshots written to", MEDIA);
