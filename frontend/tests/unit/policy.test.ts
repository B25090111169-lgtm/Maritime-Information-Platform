import { describe, expect, it } from "vitest";
import type { PolicyFeed, PolicyItem } from "@/api/types";
import { changedPages, dateLabel, failureText, homeItems, itemsOfSource, newItems } from "@/composables/policy";

function item(over: Partial<PolicyItem>): PolicyItem {
  return {
    id: over.url ?? "x",
    sourceId: "son",
    country: "NG",
    agency: "SON",
    title: "t",
    url: "https://son.gov.ng/x",
    publishedAt: null,
    firstSeen: "2026-12-05",
    lastSeen: "2026-12-05",
    baseline: true,
    ...over,
  };
}

const feed: PolicyFeed = {
  generatedAt: "2026-12-07T23:40:12+08:00",
  baselineAt: "2026-12-05",
  note: "",
  sources: [
    { id: "son", country: "NG", agency: "SON", name: "SON", url: "u", homepage: null, kind: "rss", status: "ok",
      httpStatus: 200, error: "", lastAttemptAt: "", lastSuccessAt: "", itemCount: 3 },
    { id: "tbs", country: "TZ", agency: "TBS", name: "TBS", url: "u", homepage: null, kind: "html", status: "failed",
      httpStatus: 403, error: "HTTP 403", lastAttemptAt: "", lastSuccessAt: null, itemCount: 1 },
  ],
  items: [
    item({ url: "a", title: "老通知", publishedAt: "2026-11-01" }),
    item({ url: "b", title: "新通知", baseline: false, firstSeen: "2026-12-07" }),
    item({ url: "c", title: "坦桑", sourceId: "tbs", country: "TZ", publishedAt: "2026-11-20" }),
  ],
  pages: [
    { url: "p1", title: "页", publisher: "TBS", countries: ["TZ"], entries: ["tz"], status: "ok", httpStatus: 200,
      error: "", kind: "html", lastAttemptAt: "", lastSuccessAt: "", firstCheckedAt: "2026-12-05",
      lastChangedAt: "2026-12-06" },
    { url: "p2", title: "页2", publisher: "SON", countries: ["NG"], entries: ["ng"], status: "ok", httpStatus: 200,
      error: "", kind: "html", lastAttemptAt: "", lastSuccessAt: "", firstCheckedAt: "2026-12-05",
      lastChangedAt: null },
  ],
};

describe("官方动态展示规则", () => {
  it("只把建立监测之后出现的通知算作新发现，可按国家筛选", () => {
    expect(newItems(feed).map((i) => i.title)).toEqual(["新通知"]);
    expect(newItems(feed, "TZ")).toEqual([]);
  });

  it("首页先放新发现，再用各机构最近通知补齐", () => {
    expect(homeItems(feed, 3).map((i) => i.title)).toEqual(["新通知", "坦桑", "老通知"]);
    const undated = { ...feed, items: [...feed.items, item({ url: "d", title: "无日期", firstSeen: "2026-12-08" })] };
    expect(homeItems(undated, 4).map((i) => i.title)).toEqual(["新通知", "坦桑", "老通知", "无日期"]);
  });

  it("机构列表按发布日期（没有则按首次记录）倒序，并说明是哪种日期", () => {
    expect(itemsOfSource(feed, "son").map((i) => i.title)).toEqual(["新通知", "老通知"]);
    expect(dateLabel(feed.items[0])).toBe("发布 2026-11-01");
    expect(dateLabel(feed.items[1])).toBe("首次记录 2026-12-07");
  });

  it("来源页变化与抓取失败如实显示", () => {
    expect(changedPages(feed).map((p) => p.url)).toEqual(["p1"]);
    expect(changedPages(feed, "NG")).toEqual([]);
    expect(failureText(feed.sources[1])).toBe("HTTP 403，还没有成功抓到过");
    expect(failureText(feed.sources[0])).toBe("");
  });
});
