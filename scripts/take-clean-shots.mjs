import { chromium } from "playwright";

const MEDIA = "/cursor/stores/bc-f569bda4-6219-443c-b71b-28497edf6bf1/media";
const BASE = "http://127.0.0.1:8787";

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

await page.goto(BASE, { waitUntil: "networkidle" });
await page.waitForTimeout(1500);
await page.screenshot({ path: `${MEDIA}/ui-clean-home.png`, fullPage: true });

const continueBtn = page.getByRole("button", { name: /Continue|Skip/i });
if (await continueBtn.count()) {
  await continueBtn.first().click();
  await page.waitForTimeout(1200);
}

await page.screenshot({ path: `${MEDIA}/ui-clean-shell.png`, fullPage: true });

await page.getByRole("button", { name: "Claude" }).click();
await page.waitForTimeout(1000);
await page.screenshot({ path: `${MEDIA}/ui-clean-config.png`, fullPage: true });

await browser.close();
console.log("screenshots written");
