import { expect, test } from "@playwright/test";

test("语言切换：开始核查下方三等分按钮，切换即时生效并在刷新后保留", async ({ page }) => {
  await page.goto("/check/");
  const cta = page.locator("[data-header-cta]");
  await expect(cta).toHaveText("开始核查");
  const options = page.locator("[data-lang-switch] [data-lang]");
  await expect(options).toHaveText(["中文", "EN", "PT"]);

  // 三个选项等宽，且位于「开始核查」下方
  const boxes = await options.evaluateAll((els) => els.map((el) => el.getBoundingClientRect().width));
  expect(Math.max(...boxes) - Math.min(...boxes)).toBeLessThan(1.5);
  const ctaBox = (await cta.boundingBox())!;
  const switchBox = (await page.locator("[data-lang-switch]").boundingBox())!;
  expect(switchBox.y).toBeGreaterThan(ctaBox.y + ctaBox.height);

  await page.locator('[data-lang="en"]').click();
  await expect(cta).toHaveText("Start check");
  await expect(page.locator("h1")).toHaveText("Shipment check");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator('[data-lang="en"]')).toHaveAttribute("aria-pressed", "true");

  await page.reload();
  await expect(cta).toHaveText("Start check");

  await page.locator('[data-lang="pt"]').click();
  await expect(cta).toHaveText("Verificar");
  await page.goto("/sources/");
  await expect(page.locator('[data-lang-notice="untranslated"]')).toBeVisible();

  await page.locator('[data-lang="zh"]').click();
  await expect(cta).toHaveText("开始核查");
  await expect(page.locator("[data-lang-notice]")).toHaveCount(0);
});
