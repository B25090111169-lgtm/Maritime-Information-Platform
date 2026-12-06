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

test("只提供一套主题：页头没有深浅色切换按钮", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".site-header")).toBeVisible();
  await expect(page.locator("[data-theme-toggle]")).toHaveCount(0);
  const scheme = await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme);
  expect(scheme).toBe("light");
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

test("手机出运核查：两港分段切换可用，复制清单固定底部且点击区 ≥ 44px", async ({ page }) => {
  test.skip(page.viewportSize()!.width > 600, "只在手机视口检查分段切换");
  await page.goto("/check/?to=UG&ports=mombasa,dar-es-salaam&product=瓷砖&cert=none&via=dest");
  await expect(page.locator("[data-check-verdict]")).toBeVisible();
  await expect(page.locator("[data-check-segment]")).toHaveCount(3);
  await expect(page.locator("[data-check-panel]:visible")).toHaveCount(1);
  await page.locator('[data-check-segment="dar-es-salaam"]').click();
  await expect(page.locator('[data-check-panel="dar-es-salaam"]')).toBeVisible();
  await expect(page.locator('[data-check-panel="mombasa"]')).toBeHidden();
  const bar = await page.locator("[data-check-copybar]").boundingBox();
  const viewport = page.viewportSize()!;
  expect(Math.round(bar!.y + bar!.height)).toBeLessThanOrEqual(viewport.height);
  expect(bar!.y + bar!.height).toBeGreaterThan(viewport.height - 4);
  for (const selector of ["[data-check-copy]", "[data-check-segment]"]) {
    const box = await page.locator(selector).first().boundingBox();
    expect(box!.height, selector).toBeGreaterThanOrEqual(44);
  }
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
});
