import { expect, test } from "@playwright/test";

test("空关键词只显示输入提示，不列出结果", async ({ page }) => {
  await page.goto("/search/");
  await expect(page.locator("[data-search-prompt]")).toContainText("输入关键词开始搜索");
  await expect(page.locator("[data-search-result]")).toHaveCount(0);
});

test("首页搜索框跳转到 /search/?q= 并展示匹配数量与高亮", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("搜索条文与来源").fill("PVoC");
  await page.getByRole("button", { name: "搜索" }).click();
  await expect(page).toHaveURL(/\/search\/\?q=PVoC$/);
  await expect(page.locator(".result-count")).toContainText("相关的公开内容");
  await expect(page.locator("[data-search-result]").first().locator("mark")).toBeVisible();
});

test("大小写不影响英文检索结果", async ({ page }) => {
  await page.goto("/search/?q=PVoC");
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
  const upper = await page.locator("[data-search-result] h2 a").allTextContents();
  await page.goto("/search/?q=pvoc");
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
  const lower = await page.locator("[data-search-result] h2 a").allTextContents();
  expect(lower).toEqual(upper);
  expect(upper.length).toBeGreaterThan(0);
});

test("连续中文短语按子串匹配", async ({ page }) => {
  await page.goto("/search/?q=装运前检验");
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
});

test("百分号作为字面值，不当通配符", async ({ page }) => {
  await page.goto("/search/?q=%25");
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
  const count = await page.locator("[data-search-result]").count();
  expect(count).toBeGreaterThan(0);
  expect(count).toBeLessThan(6);
});

test("高亮片段是纯文本，不会注入标签", async ({ page }) => {
  await page.goto("/search/?q=CoC");
  const excerpt = page.locator(".search-result__excerpt").first();
  await expect(excerpt).toBeVisible();
  const html = await excerpt.innerHTML();
  expect(html).not.toContain("<script");
  expect(html).not.toContain("<img");
  expect(html).toContain("<mark>");
});

test("搜索筛选 AND 组合，清除筛选保留关键词", async ({ page }) => {
  await page.goto("/search/?q=PVoC");
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
  const before = await page.locator("[data-search-result]").count();

  await page.locator(".catalog-filters summary").click();
  await page.selectOption('select[name="country"]', "KE");
  await expect(page).toHaveURL(/q=PVoC/);
  await expect(page).toHaveURL(/country=KE/);
  const after = await page.locator("[data-search-result]").count();
  expect(after).toBeLessThan(before);

  await page.getByRole("button", { name: "清除筛选" }).click();
  await expect(page).toHaveURL(/\/search\/\?q=PVoC$/);
  await expect(page.locator("[data-search-result]")).toHaveCount(before);
});

test("零结果显示空状态而不是报错", async ({ page }) => {
  await page.goto("/search/?q=完全不存在的关键词xyz");
  await expect(page.locator("[data-search-empty]")).toContainText("没有找到匹配内容");
  await expect(page.locator("[data-async-error]")).toHaveCount(0);
});

test("搜索 → 详情 → 来源 → 纠错 的完整路径", async ({ page }) => {
  await page.goto("/search/?q=SONCAP");
  await page.locator("[data-search-result] h2 a").first().click();
  await expect(page).toHaveURL(/\/e\/nigeria-soncap-building-materials\/$/);
  await expect(page.locator('[data-entry-section="sources"] [data-source-record]')).toHaveCount(10);

  await page.getByRole("link", { name: "发现错误？提交纠错" }).click();
  await expect(page).toHaveURL(/\/submit\/\?type=correction&entry=nigeria-soncap-building-materials/);
  await expect(page.locator("#submit-entry")).toHaveValue("nigeria-soncap-building-materials");
});

test("数据读取失败时显示可重试的错误状态，不伪装成没有数据", async ({ page }) => {
  await page.route("**/data/index.json", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({
        error: { code: "SERVICE_UNAVAILABLE", message: "数据库暂时不可用", fields: {} },
      }),
    }),
  );
  await page.goto("/search/?q=PVoC");
  await expect(page.locator("[data-async-error]")).toContainText("内容读取失败");
  await expect(page.locator("[data-search-empty]")).toHaveCount(0);

  await page.unroute("**/data/index.json");
  await page.locator("[data-retry]").click();
  await expect(page.locator("[data-search-result]").first()).toBeVisible();
});
