import { expect, test } from "@playwright/test";

// 静态站：投稿表单校验后打开预填的 GitHub Issue 页面，不经过任何后端。

test("纠错预填、校验，并打开预填好的 GitHub Issue", async ({ page }) => {
  await page.goto("/submit/?type=correction&entry=kenya-customs-clearance");
  await expect(page.locator("#submit-type")).toHaveValue("correction");
  await expect(page.locator("#submit-entry")).toHaveValue("kenya-customs-clearance");

  // HTTPS 校验：非 HTTPS 链接被拦在前端，定位到对应字段。
  await page.locator("#submit-description").fill("第 3 步的缴税说明需要更新。");
  await page.locator("#submit-source").fill("http://example.com/not-secure");
  await page.locator("[data-submit-button]").click();
  await expect(page.locator("#source-error")).toContainText("HTTPS");
  await expect(page.locator("#submit-source")).toBeFocused();

  await page.locator("#submit-source").fill("https://www.kra.go.ke/");
  await page.context().route("https://github.com/**", (route) =>
    route.fulfill({ status: 200, body: "stub" }),
  );
  const [popup] = await Promise.all([
    page.waitForEvent("popup"),
    page.locator("[data-submit-button]").click(),
  ]);
  await popup.waitForURL(/github\.com/);
  const url = new URL(popup.url());
  expect(url.hostname).toBe("github.com");
  expect(url.pathname).toMatch(/\/issues\/new$/);
  expect(url.searchParams.get("title")).toContain("kenya-customs-clearance");
  expect(url.searchParams.get("body")).toContain("https://www.kra.go.ke/");
  await expect(page.locator("[data-submit-success]")).toContainText("Submit new issue");
  await expect(page.locator("[data-issue-link]")).toHaveAttribute("href", popup.url());
});

test("缺少说明时阻止提交", async ({ page }) => {
  await page.goto("/submit/");
  await expect(page.locator("[data-submit-button]")).toBeDisabled();
  await page.locator("#submit-description").fill(" ");
  await expect(page.locator("[data-submit-button]")).toBeDisabled();
});

test("纠错未填关联条目时提示必填", async ({ page }) => {
  await page.goto("/submit/?type=correction");
  await page.locator("#submit-description").fill("没有填写关联条目。");
  await page.locator("[data-submit-button]").click();
  await expect(page.locator("#entry-error")).toContainText("已公开条目");
  await expect(page.locator("#submit-entry")).toBeFocused();
});

test("拒绝关联非公开条目", async ({ page }) => {
  await page.goto("/submit/?type=correction&entry=not-a-public-entry");
  await page.locator("#submit-description").fill("引用了不存在的条目。");
  await page.locator("[data-submit-button]").click();
  await expect(page.locator("#entry-error")).toContainText("不存在或未公开");
});

test("复制草稿不提交", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/submit/?type=entry");
  await page.locator("#submit-description").fill("建议新增一条内容。");
  await page.locator("[data-copy-draft]").click();
  await expect(page.locator("[data-submit-status]")).toContainText("尚未提交");
  await expect(page.locator("#submit-description")).toHaveValue("建议新增一条内容。");
});
