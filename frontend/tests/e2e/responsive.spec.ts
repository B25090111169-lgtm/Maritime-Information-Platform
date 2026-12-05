import { expect, test } from "@playwright/test";

// 390 × 844 手机视口下的可达性与可读性检查。
test("手机视口下核心页面可读且无横向溢出", async ({ page }) => {
  for (const path of [
    "/",
    "/c/product-certification/",
    "/e/kenya-pvoc-building-materials/",
    "/country/",
    "/port/",
    "/port/mombasa/",
  ]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, path).toBeLessThanOrEqual(1);
  }
});

test("服务商比对表在窄屏可横向滚动", async ({ page }) => {
  await page.goto("/providers/");
  await page.locator('[data-provider-card] input[type="checkbox"]').first().check();
  const scroller = page.locator(".provider-compare__scroll");
  await expect(scroller).toBeVisible();
  await expect(scroller).toHaveAttribute("tabindex", "0");
});

test("键盘可用：跳至正文与导航可聚焦", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.locator(".skip-link")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
});

test("表单可用：标签关联、错误可定位、焦点可见", async ({ page }) => {
  await page.goto("/submit/?type=correction");
  await expect(page.getByLabel("问题或内容说明")).toBeVisible();
  await page.getByLabel("问题或内容说明").fill("键盘可达性检查。");
  await page.locator("[data-submit-button]").click();
  await expect(page.locator("#entry-error")).toBeVisible();
  await expect(page.locator("#submit-entry")).toBeFocused();
});

test("深浅色主题切换生效并在刷新后保持", async ({ page }) => {
  await page.goto("/");
  const toggle = page.locator("[data-theme-toggle]");
  await expect(toggle).toBeVisible();

  const initial = await page.evaluate(() => document.documentElement.dataset.theme);
  const expectedNext = initial === "dark" ? "light" : "dark";
  await toggle.click();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.dataset.theme))
    .toBe(expectedNext);

  await page.reload();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.dataset.theme))
    .toBe(expectedNext);
});

test("页头吸顶策略：移动端不遮挡视口，桌面端精简吸顶且不遮挡筛选栏", async ({
  page,
  viewport,
}) => {
  await page.goto("/c/product-certification/");
  await expect(page.locator("[data-entry-card]").first()).toBeVisible();

  const headerMetrics = await page.evaluate(() => {
    const header = document.querySelector(".site-header");
    if (!header) return null;
    const style = window.getComputedStyle(header);
    return { position: style.position, height: header.getBoundingClientRect().height };
  });
  expect(headerMetrics).not.toBeNull();

  if (viewport && viewport.width < 1024) {
    expect(headerMetrics?.position).toBe("static");
  } else {
    expect(headerMetrics?.position).toBe("sticky");
    expect(headerMetrics!.height).toBeLessThanOrEqual(90);

    await page.evaluate(() => window.scrollTo(0, 600));
    const overlap = await page.evaluate(() => {
      const header = document.querySelector(".site-header")?.getBoundingClientRect();
      const filters = document.querySelector(".catalog-filters")?.getBoundingClientRect();
      if (!header || !filters) return null;
      return { headerBottom: header.bottom, filtersTop: filters.top };
    });
    expect(overlap).not.toBeNull();
    expect(overlap!.filtersTop).toBeGreaterThanOrEqual(overlap!.headerBottom);
  }
});
