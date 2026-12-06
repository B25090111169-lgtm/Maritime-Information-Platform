import { expect, test } from "@playwright/test";

// 静态构建未配置 VITE_ASSISTANT_API_BASE：页面照常渲染，提交时明确提示后端未接入，且不发出任何请求。
test("决策助手页在未配置后端时给出明确提示", async ({ page }) => {
  const assistantCalls: string[] = [];
  page.on("request", (req) => {
    if (req.url().includes("/decision-assistant")) assistantCalls.push(req.url());
  });

  await page.goto("/");
  await page.locator("[data-nav-assistant]").first().click();
  await expect(page).toHaveURL(/\/assistant\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("非洲建材出海决策助手");
  await expect(page.locator("[data-assistant-not-configured]")).toBeVisible();

  const tabs = page.getByRole("tab");
  await expect(tabs).toHaveCount(3);
  await expect(tabs.first()).toHaveAttribute("aria-selected", "true");

  await page.locator("#assistant-question").fill("出口瓷砖到肯尼亚要办 PVoC 吗？");
  await page.locator("[data-assistant-submit]").click();
  const error = page.locator('[data-assistant-error="service_unavailable"]');
  await expect(error).toBeVisible();
  await expect(error).toContainText("决策助手后端尚未接入");
  expect(assistantCalls).toEqual([]);
});
