// 官方动态的展示规则：只把“建立监测之后新出现的通知”算作新发现；
// 建立监测时页面上已有的通知只作为各机构的近期列表展示。
import type { PolicyFeed, PolicyItem, PolicyPage, PolicySource } from "@/api/types";

/** 新发现的通知：非基线，按首次发现日期倒序。 */
export function newItems(feed: PolicyFeed, country = ""): PolicyItem[] {
  return feed.items
    .filter((i) => !i.baseline && (!country || i.country === country))
    .sort((a, b) => b.firstSeen.localeCompare(a.firstSeen) || dateOf(b).localeCompare(dateOf(a)));
}

/** 某个机构列表页上最近的通知（含基线），有发布日期的按发布日期，否则按首次记录日期。 */
export function itemsOfSource(feed: PolicyFeed, sourceId: string, limit = 5): PolicyItem[] {
  return feed.items
    .filter((i) => i.sourceId === sourceId)
    .sort((a, b) => dateOf(b).localeCompare(dateOf(a)))
    .slice(0, limit);
}

/** 首页用：优先新发现，不够时用各机构最近的通知补齐（标题命中进口合规关键词的优先）。 */
export function homeItems(feed: PolicyFeed, limit = 5): PolicyItem[] {
  const fresh = newItems(feed);
  if (fresh.length >= limit) return fresh.slice(0, limit);
  const seen = new Set(fresh.map((i) => i.id));
  // 补齐时先放官方标了发布日期的，按发布日期倒序；没标日期的（只有首次记录日期）排在后面，
  // 避免建立监测当天的“首次记录”日期被误读成发布日期
  const rest = feed.items
    .filter((i) => !seen.has(i.id) && feed.sources.some((s) => s.id === i.sourceId))
    .sort(
      (a, b) =>
        Number(Boolean(b.relevant)) - Number(Boolean(a.relevant)) ||
        Number(Boolean(b.publishedAt)) - Number(Boolean(a.publishedAt)) ||
        dateOf(b).localeCompare(dateOf(a)),
    );
  return [...fresh, ...rest].slice(0, limit);
}

export function changedPages(feed: PolicyFeed, country = ""): PolicyPage[] {
  return feed.pages
    .filter((p) => p.lastChangedAt && (!country || p.countries.includes(country)))
    .sort((a, b) => (b.lastChangedAt ?? "").localeCompare(a.lastChangedAt ?? ""));
}

export function dateOf(item: PolicyItem): string {
  return item.publishedAt ?? item.firstSeen;
}

export function dateLabel(item: PolicyItem): string {
  return item.publishedAt ? `发布 ${item.publishedAt}` : `首次记录 ${item.firstSeen}`;
}

/** "2026-12-05T23:41:07+08:00" → "2026-12-05 23:41"（数据本身就是北京时间）。 */
export function formatRunTime(iso: string | null): string {
  if (!iso) return "尚未运行";
  return iso.slice(0, 16).replace("T", " ");
}

export function fetchSummary(rows: (PolicySource | PolicyPage)[]): { ok: number; total: number } {
  return { ok: rows.filter((r) => r.status === "ok").length, total: rows.length };
}

export function failureText(row: PolicySource | PolicyPage): string {
  if (row.status === "ok") return "";
  const last = row.lastSuccessAt ? `，上次抓到 ${formatRunTime(row.lastSuccessAt)}` : "，还没有成功抓到过";
  return `${row.error || "抓取失败"}${last}`;
}
