// Markdown 渲染：禁用原始 HTML，再用 DOMPurify 净化，仅允许安全链接协议。
// 任何 API 文本都不会直接交给 v-html，必须先过这里。

import DOMPurify from "dompurify";
import MarkdownIt from "markdown-it";

const renderer = new MarkdownIt({
  html: false, // 原始 HTML 一律当作纯文本
  linkify: false,
  breaks: false,
  typographer: false,
});

const ALLOWED_TAGS = [
  "p",
  "br",
  "strong",
  "em",
  "del",
  "code",
  "pre",
  "blockquote",
  "ul",
  "ol",
  "li",
  "h2",
  "h3",
  "h4",
  "h5",
  "h6",
  "a",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
  "hr",
];

const ALLOWED_ATTR = ["href", "title", "colspan", "rowspan", "scope", "rel", "target"];

// 仅允许 https/http/mailto；data:、javascript: 等一律丢弃。
const SAFE_URI = /^(?:https?:|mailto:)/i;

export function renderMarkdown(markdown: string): string {
  const html = renderer.render(markdown ?? "");
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS,
    ALLOWED_ATTR,
    ALLOWED_URI_REGEXP: SAFE_URI,
    FORBID_TAGS: ["style", "script", "iframe", "object", "embed", "form", "input"],
    FORBID_ATTR: ["style", "srcset", "formaction"],
  });
}

export function hardenExternalLinks(root: ParentNode | null): void {
  if (!root) return;
  for (const anchor of Array.from(root.querySelectorAll("a[href]"))) {
    const href = anchor.getAttribute("href") ?? "";
    if (!SAFE_URI.test(href)) {
      anchor.removeAttribute("href");
      continue;
    }
    anchor.setAttribute("rel", "noopener noreferrer");
    anchor.setAttribute("target", "_blank");
  }
}

export function isSafeHttpsUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && Boolean(url.hostname) && !url.username && !url.password;
  } catch {
    return false;
  }
}

/** 决策助手引文外链：允许 https/http，拒绝 javascript:、data: 及带凭据的地址。 */
export function isSafeExternalUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (
      (url.protocol === "https:" || url.protocol === "http:") &&
      Boolean(url.hostname) &&
      !url.username &&
      !url.password
    );
  } catch {
    return false;
  }
}
