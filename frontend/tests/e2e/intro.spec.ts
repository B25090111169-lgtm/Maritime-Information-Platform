import { expect, test } from "@playwright/test";

// 开场通行证撕开：自动化浏览器默认不播放，?intro=1 强制播放
test("首页默认无开场遮罩（自动化环境）", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".pass-intro")).toHaveCount(0);
});

test("强制播放时 1.5 秒内自行移除，且不影响首页渲染", async ({ page }) => {
  await page.goto("/?intro=1");
  await expect(page.locator(".pass-intro")).toHaveCount(1);
  await expect(page.locator(".cover-stage")).toBeVisible();
  await expect(page.locator(".pass-intro")).toHaveCount(0, { timeout: 1_500 });
});

test("点击可跳过", async ({ page }) => {
  await page.goto("/?intro=1");
  await page.locator(".pass-intro").click({ position: { x: 20, y: 200 }, force: true });
  await expect(page.locator(".pass-intro")).toHaveCount(0, { timeout: 400 });
});

test("减弱动效时不播放", async ({ browser }) => {
  const ctx = await browser.newContext({ reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await page.goto("/?intro=1");
  await expect(page.locator(".cover-stage")).toBeVisible();
  await expect(page.locator(".pass-intro")).toHaveCount(0);
  await ctx.close();
});
