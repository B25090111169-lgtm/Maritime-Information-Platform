import { describe, expect, it } from "vitest";
import {
  hardenExternalLinks,
  isSafeHttpsUrl,
  renderMarkdown,
} from "@/composables/markdown";

describe("renderMarkdown", () => {
  it("支持列表、表格、引用和链接", () => {
    const html = renderMarkdown(
      [
        "## 标题",
        "",
        "- 第一项",
        "- 第二项",
        "",
        "| 项目 | 金额 |",
        "| --- | --- |",
        "| PC1 | 500 美元 |",
        "",
        "> 引用原文",
        "",
        "[KEBS](https://www.kebs.org/)",
      ].join("\n"),
    );
    expect(html).toContain("<h2>标题</h2>");
    expect(html).toContain("<li>第一项</li>");
    expect(html).toContain("<table>");
    expect(html).toContain("<blockquote>");
    expect(html).toContain('href="https://www.kebs.org/"');
  });

  it("把原始 HTML 当作文本，不生成可执行节点", () => {
    const host = document.createElement("div");
    host.innerHTML = renderMarkdown(
      '正常文本 <script>alert(1)</script> <img src=x onerror=alert(1)>',
    );
    expect(host.querySelector("script")).toBeNull();
    expect(host.querySelector("img")).toBeNull();
    expect(host.querySelector("[onerror]")).toBeNull();
    // 原始标签以转义文本形式保留，读者仍能看到内容。
    expect(host.textContent).toContain("<script>alert(1)</script>");
  });

  it("不生成 javascript: 或 data: 协议的链接", () => {
    const host = document.createElement("div");
    host.innerHTML = renderMarkdown("[点我](javascript:alert(1)) [文件](data:text/html,hi)");
    expect(host.querySelectorAll("a")).toHaveLength(0);
    expect(host.textContent).toContain("javascript:alert(1)");
  });
});

describe("hardenExternalLinks", () => {
  it("为外链补上 rel=noopener noreferrer", () => {
    const root = document.createElement("div");
    root.innerHTML = '<a href="https://example.com/a">外链</a>';
    hardenExternalLinks(root);
    const anchor = root.querySelector("a")!;
    expect(anchor.getAttribute("rel")).toBe("noopener noreferrer");
    expect(anchor.getAttribute("target")).toBe("_blank");
  });

  it("移除不安全协议的 href", () => {
    const root = document.createElement("div");
    root.innerHTML = '<a href="ftp://example.com/a">下载</a>';
    hardenExternalLinks(root);
    expect(root.querySelector("a")!.hasAttribute("href")).toBe(false);
  });
});

describe("isSafeHttpsUrl", () => {
  it("只接受带主机名、无内嵌凭据的 HTTPS 链接", () => {
    expect(isSafeHttpsUrl("https://www.kebs.org/a")).toBe(true);
    expect(isSafeHttpsUrl("http://www.kebs.org/a")).toBe(false);
    expect(isSafeHttpsUrl("https://user:pass@example.com")).toBe(false);
    expect(isSafeHttpsUrl("javascript:alert(1)")).toBe(false);
    expect(isSafeHttpsUrl("not a url")).toBe(false);
  });
});
