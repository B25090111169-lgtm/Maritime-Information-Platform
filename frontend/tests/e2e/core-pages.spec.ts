import { expect, test } from "@playwright/test";

test("首页首屏以核查为主角，下方展示证据、分类、精选路径、近 7 天变更与最新核验条目", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /查一票货\s*能不能装船/ })).toBeVisible();
  await expect(page.locator("[data-home-check-form]")).toBeVisible();
  await expect(page.locator("[data-home-source-count]")).toHaveText("87");
  await expect(page.locator("[data-home-evidence] a[href$='/sources/']")).toBeVisible();
  await expect(page.locator(".category-index li")).toHaveCount(12);
  await expect(page.locator("[data-home-paths] article")).toHaveCount(3);
  await expect(page.locator("[data-home-changes]")).toContainText("不是对政策的实时监测");
  await expect(page.locator("[data-home-latest] [data-entry-card]")).toHaveCount(5);
});

test("分类页筛选写入 URL，刷新与后退都能还原", async ({ page }) => {
  await page.goto("/c/product-certification/");
  await expect(page.locator("[data-entry-card]")).toHaveCount(7);

  // 无筛选时面板默认折叠（沿用原型），先展开再选择。
  await page.locator(".catalog-filters summary").click();
  await page.selectOption('select[name="country"]', "KE");
  await expect(page).toHaveURL(/country=KE/);
  await expect(page.locator("[data-entry-card]")).toHaveCount(1);
  await expect(page.locator("[data-entry-card]")).toContainText("肯尼亚建材 PVoC 合格评定");

  await page.reload();
  // 已有生效筛选时面板自动展开，选中值可直接读取。
  await expect(page.locator('select[name="country"]')).toHaveValue("KE");
  await expect(page.locator("[data-entry-card]")).toHaveCount(1);

  await page.goBack();
  await expect(page).toHaveURL(/\/c\/product-certification\/$/);
  await expect(page.locator("[data-entry-card]")).toHaveCount(7);
});

test("空分类返回正常页面与空状态，而不是 404", async ({ page }) => {
  await page.goto("/c/warehousing/");
  await expect(page.locator("[data-category-empty]")).toContainText("该分类暂无公开条目");
  await expect(page.locator("[data-async-notfound]")).toHaveCount(0);
});

test("条目页按固定顺序展示结论、流程、来源与关联条目", async ({ page }) => {
  await page.goto("/e/kenya-pvoc-building-materials/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("肯尼亚建材 PVoC 合格评定");
  for (const section of ["summary", "scope", "steps", "cost-duration", "sources", "pitfalls", "related"]) {
    await expect(page.locator(`[data-entry-section="${section}"]`)).toBeVisible();
  }
  await expect(page.locator('[data-entry-section="cost-duration"]')).toContainText(
    "官方来源未说明",
  );
  await expect(page.locator('[data-entry-section="sources"] [data-source-record]')).toHaveCount(11);
  await expect(page.locator('[data-entry-section="related"] [data-entry-card]')).toHaveCount(3);
  await expect(page.locator("[data-entry-body] table")).toHaveCount(0);

  const firstSource = page.locator("[data-source-record] a").first();
  await expect(firstSource).toHaveAttribute("rel", "noopener noreferrer");
  await expect(firstSource).toHaveAttribute("href", /^https:\/\//);
});

test("条目页可跳转到分类、国别与关联条目", async ({ page }) => {
  await page.goto("/e/kenya-pvoc-building-materials/");
  await page.locator(".entry-tags a", { hasText: "产品认证" }).click();
  await expect(page).toHaveURL(/\/c\/product-certification\/$/);

  await page.goto("/e/kenya-pvoc-building-materials/");
  await page.locator('.entry-tags a:text-is("KE")').click();
  await expect(page).toHaveURL(/\/country\/KE\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("肯尼亚");
});

test("国别页固定四组，空组单独提示；未知国别走站内 404", async ({ page }) => {
  await page.goto("/country/KE/");
  const keys = ["access", "tax", "logistics", "payment"];
  for (const key of keys) {
    await expect(page.locator(`[data-country-section="${key}"]`)).toBeVisible();
  }
  await expect(page.locator('[data-country-section="logistics"]')).toContainText(
    "该主题暂无公开条目",
  );
  await expect(page.locator('[data-country-section="access"] [data-entry-card]')).toHaveCount(1);

  await page.goto("/country/zz/");
  await expect(page.locator("[data-async-notfound]")).toContainText("页面未找到");
});

test("国别代码小写可兼容", async ({ page }) => {
  await page.goto("/country/ke/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("肯尼亚");
});

test("路径页按顺序展示步骤与核验状态", async ({ page }) => {
  await page.goto("/p/east-africa-conformity-assessment/");
  await expect(page.locator("[data-path-step]")).toHaveCount(3);
  await expect(page.locator("[data-path-step]").first()).toContainText("第 1 步");
  await expect(page.locator("[data-path-step] [data-review-badge]").first()).toBeVisible();
  await page.locator("[data-path-step] h2 a").first().click();
  await expect(page).toHaveURL(/\/e\/kenya-pvoc-building-materials\/$/);
});

test("来源页列出全部 87 条引文并可分页", async ({ page }) => {
  await page.goto("/sources/");
  await expect(page.locator(".trust-section", { hasText: "当前来源记录" })).toContainText("87 条");
  await expect(page.locator("[data-source-record]")).toHaveCount(20);
  await page.getByRole("button", { name: "下一页" }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.locator("[data-source-record]")).toHaveCount(20);
});

test("更新日志按日期倒序并标注首次发布", async ({ page }) => {
  await page.goto("/changelog/");
  await expect(page.locator("[data-changelog-entry]")).toHaveCount(14);
  await expect(page.locator("[data-changelog-entry]").first()).toContainText("无（首次发布）");
});

test("关于页统计数来自 API", async ({ page }) => {
  await page.goto("/about/");
  await expect(page.locator("[data-about-entry-count]")).toHaveText("14");
  await expect(page.locator("[data-about-source-count]")).toHaveText("87");
  await expect(page.locator("[data-about-changelog-count]")).toHaveText("14");
  await expect(page.locator("body")).toContainText("不构成法律、税务或清关意见");
});

test("服务商页支持双条件筛选与最多三家比对", async ({ page }) => {
  await page.goto("/providers/");
  await expect(page.locator("[data-provider-card]")).toHaveCount(3);

  await page.selectOption('select[name="country"]', "NG");
  await expect(page.locator("[data-provider-card]")).toHaveCount(2);
  await page.selectOption('select[name="service"]', "肯尼亚 PVoC");
  await expect(page.locator("[data-provider-card]")).toHaveCount(2);

  await page.locator('[data-provider-card] input[type="checkbox"]').first().check();
  await page.selectOption('select[name="country"]', "");
  await expect(page.locator("[data-compare-provider]")).toHaveCount(1);

  await page.selectOption('select[name="service"]', "");
  await expect(page.locator("[data-provider-card]")).toHaveCount(3);
  // check() 幂等：对已勾选的那家不会取消，最终三家全部进入比对。
  const boxes = page.locator('[data-provider-card] input[type="checkbox"]');
  for (let index = 0; index < 3; index += 1) {
    await boxes.nth(index).check();
  }
  await expect(page.locator("[data-compare-provider]")).toHaveCount(3);
  await expect(page.locator(".provider-selection-status")).toContainText("已选择 3 家");

  await page.locator("[data-compare-provider] button").first().click();
  await expect(page.locator("[data-compare-provider]")).toHaveCount(2);
});

test("未知路径走自定义 404 并可返回首页", async ({ page }) => {
  await page.goto("/no-such-page/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("页面未找到");
  await page.getByRole("link", { name: "返回首页" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("无尾斜杠地址可访问并规范化为旧格式", async ({ page }) => {
  await page.goto("/c/product-certification?country=KE");
  await expect(page).toHaveURL(/\/c\/product-certification\/\?country=KE$/);
  await expect(page.locator("[data-entry-card]")).toHaveCount(1);
});

test("不存在的条目走站内 404", async ({ page }) => {
  await page.goto("/e/not-a-real-entry/");
  await expect(page.getByRole("heading", { name: "页面未找到" })).toBeVisible();
});

test("首页核心管控卡：十一国（含南非与葡语五国）、行内链接到条目、整卡进入国别页", async ({ page }) => {
  await page.goto("/");
  const cards = page.locator("[data-control-card]");
  await expect(cards).toHaveCount(11);
  await expect(page.locator('[data-control-card="ZA"]')).toHaveCount(1);
  for (const code of ["AO", "MZ", "CV", "GW", "ST"]) {
    await expect(page.locator(`[data-control-card="${code}"]`)).toHaveCount(1);
  }
  // 只有需要留意的国家带橙色顶线标记
  await expect(page.locator("[data-control-card].is-attention")).toHaveCount(4);
  await expect(page.locator('[data-control-card="ZA"]')).toHaveClass(/is-attention/);
  await expect(page.locator('[data-control-card="NG"]')).toHaveClass(/is-attention/);

  await page.locator('[data-control-card="KE"]').getByRole("link", { name: "IDF · 持牌清关代理" }).click();
  await expect(page).toHaveURL(/\/e\/kenya-customs-clearance\/$/);

  await page.goto("/");
  await page.locator('[data-control-card="GH"]').getByRole("link", { name: "加纳", exact: true }).click();
  await expect(page).toHaveURL(/\/country\/GH\/$/);
  await expect(page.locator("[data-country-summary]")).toContainText("特马港");
});

test("港口总览与港口页：单据、办理顺序、转运、关联条目和官方来源", async ({ page }) => {
  await page.goto("/port/");
  await expect(page.locator("[data-port-index] li")).toHaveCount(5);
  await page.getByRole("link", { name: "蒙巴萨港" }).click();
  await expect(page).toHaveURL(/\/port\/mombasa\/$/);
  await expect(page.getByRole("heading", { level: 1, name: "蒙巴萨港" })).toBeVisible();
  await expect(page.locator('[data-port-section="steps"] li')).toHaveCount(4);
  await expect(page.getByRole("heading", { name: "转运乌干达" })).toBeVisible();
  await expect(page.locator(".port-page__controls")).toContainText("乌干达");
  await expect(page.locator("[data-source-record]").first()).toContainText("Kenya Revenue Authority");

  const response = await page.goto("/port/no-such-port/");
  expect(response?.ok()).toBeTruthy();
  await expect(page.locator("[data-async-notfound]")).toBeVisible();
});

test("页头港口与航运信息在新窗口打开外部站点", async ({ page }) => {
  await page.goto("/");
  const ports = page.locator('[data-external-nav="ports"]');
  await expect(ports).toHaveAttribute("href", "https://www.trackipi.com/zh/ports/list/global/");
  await expect(ports).toHaveAttribute("target", "_blank");
  const shipping = page.locator('[data-external-nav="shipping"]');
  await expect(shipping).toHaveAttribute("href", "https://www.hifleet.com/");
  await expect(shipping).toHaveAttribute("target", "_blank");
});

test("南非德班港页面列出单据与办理顺序", async ({ page }) => {
  await page.goto("/port/durban/");
  await expect(page.getByRole("heading", { level: 1, name: "德班港" })).toBeVisible();
  await expect(page.locator('[data-port-section="steps"] li')).toHaveCount(4);
});

test("首页核查表单：选进口国、填品类后带条件进入核查页", async ({ page }) => {
  await page.goto("/");
  await page.selectOption('[data-home-check-field="to"]', "KE");
  await page.locator('[data-home-check-field="product"]').fill("瓷砖");
  await page.locator("[data-home-check]").click();
  await expect(page).toHaveURL(/\/check\/\?to=KE&product=/);
  await expect(page.locator("[data-check-verdict]")).toBeVisible();
});

test("更新日志署名为流程说明，不写具体 AI 产品名", async ({ page }) => {
  await page.goto("/changelog/");
  await expect(page.locator("[data-changelog-process]")).toContainText("AI 起草，维护者对照官方原文核验");
  await expect(page.locator(".changelog-list")).not.toContainText("Kimi");
  await expect(page.locator(".changelog-list")).not.toContainText("Claude");
});

test("滚动渐显：下方卡片先隐藏，滚到后淡入；减少动态效果时不隐藏", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto("/");
  const lastPath = page.locator("[data-home-paths] article").last();
  await expect(lastPath).toHaveAttribute("data-reveal", "pending");
  await lastPath.scrollIntoViewIfNeeded();
  await expect(lastPath).not.toHaveAttribute("data-reveal", "pending");
  await expect(lastPath).toHaveCSS("opacity", "1");
  await ctx.close();

  const reduced = await browser.newContext({ reducedMotion: "reduce" });
  const page2 = await reduced.newPage();
  await page2.goto("/");
  await expect(page2.locator("[data-home-paths] article").first()).toBeVisible();
  await expect(page2.locator("[data-reveal]")).toHaveCount(0);
  await reduced.close();
});

test("主导航下拉菜单：桌面悬停展开国别，Esc 收起；触屏点箭头展开", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto("/");
  await page.hover('[data-menu="country"] > a');
  const menu = page.locator('[data-nav-menu="country"]');
  await expect(menu.locator(".nav-menu__list a")).toHaveCount(11);
  await expect(menu).toContainText("South Africa");
  await expect(menu).toContainText("Mozambique");
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await ctx.close();

  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const m = await mobile.newPage();
  await m.goto("/");
  await m.locator('[data-menu-toggle="path"]').tap();
  await expect(m.locator('[data-nav-menu="path"] .nav-menu__list a')).toHaveCount(3);
  await m.locator('[data-nav-menu="path"] .nav-menu__list a').first().tap();
  await expect(m).toHaveURL(/\/p\/[^/]+\/$/);
  await expect(m.locator(".nav-menu")).toHaveCount(0);
  await mobile.close();
});

test("首页底部国家跑马灯：英文名 + 国旗，减少动态效果时不滚动", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto("/");
  const marquee = page.locator("[data-country-marquee]");
  await expect(marquee.locator("ul").first().locator("li")).toHaveCount(11);
  await expect(marquee.locator("ul").first()).toContainText("Nigeria");
  await expect(marquee.locator("ul").first().locator(".flag-icon")).toHaveCount(11);
  expect(await marquee.locator(".country-marquee__track").evaluate((el) => getComputedStyle(el).animationName)).toBe("country-marquee");
  await ctx.close();

  const reduced = await browser.newContext({ reducedMotion: "reduce" });
  const p2 = await reduced.newPage();
  await p2.goto("/");
  expect(await p2.locator(".country-marquee__track").evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
  await reduced.close();
});

test("1280 宽页头：导航不压字标和右侧按钮，放不下的入口收进「更多」", async ({ browser }) => {
  for (const lang of ["zh", "en", "pt"]) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(`/about/?lang=${lang}`);
    const more = page.locator("[data-nav-more]");
    await expect(more).toBeVisible();
    const box = await page.evaluate(() => {
      const nav = document.querySelector(".site-header__nav")!;
      const brand = document.querySelector<HTMLElement>(".site-header__brand")!;
      const visible = Array.from(nav.children).map((el) => el.getBoundingClientRect()).filter((r) => r.width > 0);
      return {
        brandRight: brand.getBoundingClientRect().left + brand.scrollWidth,
        actionsLeft: document.querySelector(".site-header__actions")!.getBoundingClientRect().left,
        navLeft: visible[0].left,
        navRight: visible[visible.length - 1].right,
      };
    });
    expect(box.navLeft).toBeGreaterThan(box.brandRight);
    expect(box.navRight).toBeLessThan(box.actionsLeft);
    await page.locator('[data-menu-toggle="more"]').click();
    await expect(page.locator('[data-nav-menu="more"] .nav-menu__list a[href$="/about/"]')).toBeVisible();
    await ctx.close();
  }
});
