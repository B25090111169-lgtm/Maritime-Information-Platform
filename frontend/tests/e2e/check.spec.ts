import { expect, test } from "@playwright/test";

// 出运核查与换汇比较。E2E_BASE_PATH 用于在 Pages 子路径下回归（同时以 VITE_BASE 构建）。
const BASE = (process.env.E2E_BASE_PATH ?? "").replace(/\/$/, "");

test("首页按钮 → 两港对照 → 点开依据 → 复制清单", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto(`${BASE}/`);
  await expect(page.locator("[data-home-check]")).toBeVisible();
  await page.locator("[data-home-check-example]").click();
  await expect(page).toHaveURL(/\/check\/\?.*to=UG/);
  await expect(page.locator("[data-check-verdict]")).toHaveAttribute("data-check-verdict", "hold");
  await expect(page.locator("[data-check-verdict] h2")).not.toContainText("可以装船");
  // 港口在第三国：先问在哪里进口
  await page.locator('[data-check-question="importAt"] button', { hasText: "经港口过境" }).click();
  await expect(page.locator("[data-check-question]")).toHaveCount(0);
  await expect(page.locator('[data-check-panel="common"]')).toContainText("单一关税区");
  await expect(page.locator('[data-check-panel="mombasa"]')).toBeVisible();
  await expect(page.locator('[data-check-panel="dar-es-salaam"]')).toBeVisible();
  // 点开原文
  const source = page.locator('[data-check-block="dest"] details').first();
  await source.locator("summary").click();
  await expect(source.locator("[data-check-source-link]")).toHaveAttribute("href", /^https?:\/\//);
  // 打开条目依据
  await page.locator('[data-check-block="dest"] [data-check-evidence] a').first().click();
  await expect(page).toHaveURL(/\/e\/uganda-pvoc-building-materials\/$/);
  await page.goBack();
  await page.locator("[data-check-copy]").click();
  await expect(page.locator("[data-check-copy]")).toContainText("已复制");
  const text = await page.evaluate(() => navigator.clipboard.readText());
  expect(text).toContain("事项｜谁来确认｜完成凭据｜影响的下一步｜依据");
  expect(text).toContain("/e/uganda-pvoc-building-materials/");
});

test("从蒙巴萨港页进入：先追问进口国，不预填", async ({ page }) => {
  await page.goto(`${BASE}/port/mombasa/`);
  await page.locator("[data-port-check]").click();
  await expect(page).toHaveURL(/\/check\/\?ports=mombasa$/);
  await expect(page.locator('[data-check-question="to"]')).toBeVisible();
  await expect(page.locator("[data-check-verdict]")).toHaveAttribute("data-check-verdict", "verify-first");
  await page.locator('[data-check-question="to"] button', { hasText: "乌干达" }).click();
  await expect(page.locator('[data-check-block="dest"]')).toContainText("乌干达");
  // 无 HS 编码仍有待核实清单
  await expect(page.locator('[data-check-block="dest"]')).toContainText("HS 编码");
});

test("改为肯尼亚后重新计算，乌干达内容不残留；南非只给单港", async ({ page }) => {
  await page.goto(`${BASE}/check/?to=UG&ports=mombasa,dar-es-salaam&product=瓷砖&via=dest`);
  await expect(page.locator("#check-dest")).toContainText("乌干达");
  await page.locator("[data-check-edit]").click();
  await page.locator("#check-to").selectOption("KE");
  await page.locator("[data-check-submit]").click();
  await expect(page.locator("#check-dest")).toContainText("肯尼亚");
  await expect(page.locator("[data-check-result]")).not.toContainText("乌干达");

  await page.goto(`${BASE}/country/ZA/`);
  await page.locator("[data-country-check]").click();
  await expect(page.locator("[data-check-single-port]")).toContainText("德班港");
  await expect(page.locator('[data-check-panel="common"]')).toHaveCount(0);
});

test("入口：导航、国别摘要、搜索少结果提示、页脚实用工具", async ({ page }) => {
  await page.goto(`${BASE}/country/UG/`);
  await expect(page.locator("[data-nav-check]")).toBeVisible();
  await expect(page.locator("[data-nav-fx]")).toHaveAttribute("href", /\/tools\/fx\/$/);
  await expect(page.locator("[data-country-check]")).toContainText("比较蒙巴萨与达累斯萨拉姆");
  await page.goto(`${BASE}/search/?q=${encodeURIComponent("不存在的关键词xyz")}`);
  await expect(page.locator("[data-search-check-hint]")).toBeVisible();
  await page.locator("[data-footer-tools] a[href$='/tools/fx/']").click();
  await expect(page).toHaveURL(/\/tools\/fx\/$/);
});

test("换汇比较：牌价好但手续费高的一家排在后面；缺费不给最划算", async ({ page }) => {
  await page.goto(`${BASE}/tools/fx/`);
  const a = page.locator('[data-fx-channel="0"]');
  const b = page.locator('[data-fx-channel="1"]');
  for (const [box, rate, fee] of [[a, "0.9100", "200"], [b, "0.9150", "0"]] as const) {
    await box.locator("[data-fx-rate]").fill(rate);
    await box.locator("[data-fx-fee]").fill(fee);
    await box.locator("[data-fx-arrival]").fill("实时");
    await box.locator("[data-fx-valid]").fill("2099-12-31");
  }
  await expect(page.locator("[data-fx-best]")).toContainText("渠道 B");
  await expect(page.locator("tbody tr").first()).toContainText("渠道 B");
  await a.locator("[data-fx-fee]").fill("");
  await expect(page.locator("[data-fx-no-best]")).toBeVisible();
});

test("换汇比较：银行官网牌价入口只给链接，可按银行新建渠道", async ({ page }) => {
  await page.goto(`${BASE}/tools/fx/`);
  const banks = page.locator("[data-fx-bank]");
  await expect(banks).toHaveCount(4);
  const hsbc = page.locator('[data-fx-bank="hsbc-cn"]');
  await expect(hsbc.locator("a")).toHaveAttribute("target", "_blank");
  await expect(hsbc).toContainText("公开牌价");
  await hsbc.locator("[data-fx-bank-add]").click();
  await expect(page.locator('[data-fx-channel="2"] .fx-channel__name')).toHaveValue("汇丰银行（中国内地）");
});
