import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { RouterLinkStub } from "@vue/test-utils";
import AsyncState from "@/components/AsyncState.vue";
import EntryCardItem from "@/components/EntryCardItem.vue";
import EntryFilters from "@/components/EntryFilters.vue";
import ReviewBadge from "@/components/ReviewBadge.vue";
import ReviewNotice from "@/components/ReviewNotice.vue";
import SourceList from "@/components/SourceList.vue";
import type { EntryCard } from "@/api/types";

const global = { stubs: { RouterLink: RouterLinkStub } };

const entry: EntryCard = {
  slug: "kenya-pvoc-building-materials",
  title: "肯尼亚建材 PVoC 合格评定",
  category: { id: "product-certification", slug: "product-certification", name: "产品认证" },
  countries: ["KE"],
  industries: ["建材", "建筑与工程"],
  audience: ["出口商"],
  summary: "装运前取得 CoC。",
  cost: null,
  cost_kind: "unknown",
  duration: null,
  last_verified: "2026-11-28",
  review_due_date: "2026-12-28",
  status: "published",
  review_state: "current",
};

describe("ReviewBadge", () => {
  it("用文字而非仅颜色区分状态", () => {
    for (const [state, label] of [
      ["current", "已核验"],
      ["due", "待复核"],
      ["expired", "已失效"],
    ] as const) {
      const wrapper = mount(ReviewBadge, {
        props: { state, lastVerified: "2026-11-28" },
      });
      expect(wrapper.text()).toContain(label);
      expect(wrapper.classes()).toContain(`review-badge--${state}`);
    }
  });
});

describe("ReviewNotice", () => {
  it("待复核与已失效分别给出明确说明", () => {
    const due = mount(ReviewNotice, {
      props: { state: "due", reviewDueDate: "2026-11-30" },
    });
    expect(due.text()).toContain("待复核");
    expect(due.text()).toContain("并非失效");

    const expired = mount(ReviewNotice, {
      props: { state: "expired", reviewDueDate: "2026-11-30" },
    });
    expect(expired.text()).toContain("已失效");
    expect(expired.text()).toContain("历史追溯");
  });

  it("已核验状态不额外提示", () => {
    const wrapper = mount(ReviewNotice, {
      props: { state: "current", reviewDueDate: "2026-12-28" },
    });
    expect(wrapper.find("[data-review-notice]").exists()).toBe(false);
  });
});

describe("EntryCardItem", () => {
  it("同屏展示事项、国别、分类、行业、核验日期与状态", () => {
    const wrapper = mount(EntryCardItem, { props: { entry }, global });
    const text = wrapper.text();
    expect(text).toContain("肯尼亚建材 PVoC 合格评定");
    expect(text).toContain("KE");
    expect(text).toContain("产品认证");
    expect(text).toContain("建材 / 建筑与工程");
    expect(text).toContain("2026-11-28");
    expect(text).toContain("已核验");
    expect(wrapper.findComponent(RouterLinkStub).props().to).toBe(
      "/e/kenya-pvoc-building-materials/",
    );
  });
});

describe("SourceList", () => {
  it("缺少发布日期时显示“发布日期未注明”，外链带 rel", () => {
    const wrapper = mount(SourceList, {
      props: {
        sources: [
          {
            id: 1,
            entry_slug: entry.slug,
            publisher: "Kenya Bureau of Standards",
            title: "Pre-Export Verification of Conformity",
            url: "https://www.kebs.org/pre-export-verification-of-conformity/",
            published_at: null,
            quote: "PVOC Program is a conformity assessment program…",
          },
        ],
      },
      global,
    });
    expect(wrapper.text()).toContain("发布日期未注明");
    const anchor = wrapper.get("a");
    expect(anchor.attributes("rel")).toBe("noopener noreferrer");
    expect(anchor.attributes("href")).toMatch(/^https:\/\//);
  });
});

describe("AsyncState", () => {
  it("请求失败时报错并提供重试，不伪装为空数据", async () => {
    const wrapper = mount(AsyncState, {
      props: {
        status: "error",
        error: { message: "数据库暂时不可用" } as never,
      },
      global,
    });
    expect(wrapper.find("[data-async-error]").exists()).toBe(true);
    expect(wrapper.text()).toContain("这不代表站内没有相关内容");
    await wrapper.get("[data-retry]").trigger("click");
    expect(wrapper.emitted("retry")).toHaveLength(1);
  });

  it("404 走站内未找到状态", () => {
    const wrapper = mount(AsyncState, { props: { status: "notfound" }, global });
    expect(wrapper.find("[data-async-notfound]").exists()).toBe(true);
  });

  it("成功但列表为空时显示空状态而非错误", () => {
    const wrapper = mount(AsyncState, {
      props: { status: "success", isEmpty: true, emptyTitle: "该分类暂无公开条目" },
      global,
    });
    expect(wrapper.find("[data-async-empty]").exists()).toBe(true);
    expect(wrapper.find("[data-async-error]").exists()).toBe(false);
  });

  it("加载态展示骨架屏与可读状态文案", () => {
    const wrapper = mount(AsyncState, {
      props: { status: "loading", loadingText: "正在加载条目…" },
      global,
    });
    expect(wrapper.find("[data-async-loading]").exists()).toBe(true);
    expect(wrapper.text()).toContain("正在加载条目…");
  });
});

describe("EntryFilters", () => {
  it("展示已选筛选数量徽章并在无筛选时隐藏", () => {
    const facets = { countries: ["KE", "NG"], industries: ["建材"], audiences: ["出口商"] };
    const empty = mount(EntryFilters, {
      props: { facets, selected: {} },
    });
    expect(empty.find("[data-filter-count]").exists()).toBe(false);

    const active = mount(EntryFilters, {
      props: { facets, selected: { country: "KE", cost: "free", updated: "30" } },
    });
    expect(active.find("[data-filter-count]").text()).toContain("已选 3 项");
  });
});

describe("ReviewBadge 日期显示", () => {
  it("默认展示核验日期；列表卡片显式关闭时只留状态文字", () => {
    const withDate = mount(ReviewBadge, {
      props: { state: "current", lastVerified: "2026-11-28" },
    });
    expect(withDate.text()).toContain("核验日期 2026-11-28");

    const withoutDate = mount(ReviewBadge, {
      props: { state: "current", lastVerified: "2026-11-28", showDate: false },
    });
    expect(withoutDate.text()).not.toContain("核验日期");
    expect(withoutDate.text()).toContain("已核验");
  });
});
