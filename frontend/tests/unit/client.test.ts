import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, buildQuery, clearDataCache, tokenizeQuery } from "@/api/client";
import { issueUrl } from "@/composables/issue";

function card(slug: string, extra: Record<string, unknown> = {}) {
  return {
    slug,
    title: `${slug} 标题`,
    category: { id: "c1", slug: "product-certification", name: "产品认证" },
    countries: ["KE"],
    industries: ["建材"],
    audience: ["出口商"],
    summary: `${slug} 摘要`,
    cost: null,
    cost_kind: "unknown",
    duration: null,
    last_verified: "2026-11-01",
    review_due_date: "2027-05-01",
    status: "published",
    review_state: "current",
    ...extra,
  };
}

const facets = { countries: ["KE", "NG"], industries: ["建材"], audiences: ["出口商"] };
const files: Record<string, unknown> = {
  "index.json": {
    today: "2026-12-04",
    facets: { "": facets, "product-certification": facets },
    entries: [
      {
        card: card("kenya-pvoc", { title: "肯尼亚 PVoC 建材", last_verified: "2026-11-20" }),
        text: { body: "PVoC 证书", scope: "", steps_search: "", steps: "", sources: "" },
      },
      {
        card: card("nigeria-soncap", { countries: ["NG"], cost_kind: "paid", summary: "需要 PVoC 吗？不需要" }),
        text: { body: "SONCAP", scope: "", steps_search: "", steps: "", sources: "" },
      },
    ],
  },
  "providers.json": {
    items: [
      { id: "a", name: "A", countries: ["KE"], services: ["肯尼亚 PVoC"] },
      { id: "b", name: "B", countries: ["NG"], services: ["SONCAP"] },
    ],
    facets: { countries: ["KE", "NG"], services: [] },
  },
  "stats.json": { public_entry_count: 6, source_count: 45, changelog_count: 6 },
};

beforeEach(() => {
  clearDataCache();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const file = url.replace(/^.*\/data\//, "");
      return file in files
        ? new Response(JSON.stringify(files[file]), { status: 200 })
        : new Response("not found", { status: 404 });
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("buildQuery", () => {
  it("忽略空值并保留有效参数", () => {
    expect(buildQuery({ category: "product-certification", country: null, page: 2, q: "" })).toBe(
      "?category=product-certification&page=2",
    );
    expect(buildQuery({})).toBe("");
  });
});

describe("静态数据客户端", () => {
  it("从 BASE_URL 下的 data/ 读取 JSON", async () => {
    await expect(api.stats()).resolves.toEqual(files["stats.json"]);
    expect(fetch).toHaveBeenCalledWith("/data/stats.json", expect.anything());
  });

  it("缺失文件标记为 isNotFound，供页面走站内 404", async () => {
    const caught = await api.entry("missing").catch((error: unknown) => error);
    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).isNotFound).toBe(true);
  });

  it("列表按国别 / 费用筛选并分页", async () => {
    const all = await api.entries({});
    expect(all.items.map((e) => e.slug)).toEqual(["kenya-pvoc", "nigeria-soncap"]);
    expect((await api.entries({ country: "ng" })).items.map((e) => e.slug)).toEqual(["nigeria-soncap"]);
    expect((await api.entries({ cost: "paid" })).total).toBe(1);
    const paged = await api.entries({ page: 2, page_size: 1 });
    expect(paged).toMatchObject({ total: 2, page: 2, page_size: 1 });
    expect(paged.items).toHaveLength(1);
  });

  it("未知分类返回 404", async () => {
    await expect(api.entries({ category: "nope" })).rejects.toMatchObject({ status: 404 });
  });

  it("搜索：标题命中优先、大小写不敏感、返回高亮片段", async () => {
    const result = await api.search({ q: "pvoc" });
    expect(result.items.map((hit) => hit.entry.slug)).toEqual(["kenya-pvoc", "nigeria-soncap"]);
    expect(result.items[1]!.excerpt.find((s) => s.matched)?.text).toBe("PVoC");
    expect((await api.search({ q: "" })).total).toBe(0);
  });

  it("过长查询返回 422", async () => {
    expect(() => tokenizeQuery("a".repeat(121))).toThrow(ApiError);
    await expect(api.search({ q: "a ".repeat(13) })).rejects.toMatchObject({ status: 422 });
  });

  it("服务商支持可选筛选参数与 AbortSignal 两种调用方式", async () => {
    expect((await api.providers({ country: "KE" })).items.map((p) => p.id)).toEqual(["a"]);
    expect((await api.providers(new AbortController().signal)).items).toHaveLength(2);
  });
});

describe("issueUrl", () => {
  it("生成预填的 GitHub Issue 链接", () => {
    const url = new URL(issueUrl({ title: "[纠错] x", body: "内容", labels: ["纠错"] }));
    expect(url.hostname).toBe("github.com");
    expect(url.pathname).toMatch(/\/issues\/new$/);
    expect(url.searchParams.get("title")).toBe("[纠错] x");
    expect(url.searchParams.get("body")).toBe("内容");
    expect(url.searchParams.get("labels")).toBe("纠错");
  });
});
