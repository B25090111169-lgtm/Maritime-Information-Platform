import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, RouterLinkStub } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import type { DecisionAssistantData, DecisionCitation } from "@/api/types";
import AssistantChecklistSection from "@/components/AssistantChecklistSection.vue";
import AssistantCitationList from "@/components/AssistantCitationList.vue";
import AssistantCompareTable from "@/components/AssistantCompareTable.vue";
import AssistantOverview from "@/components/AssistantOverview.vue";
import { clearDataCache } from "@/api/client";
import { resetCatalogForTests } from "@/composables/useCatalog";
import AssistantView from "@/views/AssistantView.vue";

const stubGlobal = { stubs: { RouterLink: RouterLinkStub } };

function makeCitation(overrides: Partial<DecisionCitation> = {}): DecisionCitation {
  return {
    entry_slug: "kenya-pvoc-building-materials",
    entry_title: "肯尼亚建材 PVoC 合格评定",
    country_code: "KE",
    source_id: 1,
    publisher: "KEBS",
    title: "PVoC Guidelines <script>alert(1)</script>",
    quote: "Goods must obtain CoC before shipment.<img src=x onerror=alert(1)>",
    url: "https://www.kebs.org/pvoc",
    published_at: null,
    last_verified: "2026-11-28",
    effective_from: "2026-01-01",
    review_state: "due",
    unverified_source_note: "该 PDF 下载前超时，未能直接复核全文。",
    ...overrides,
  };
}

function makeAssistantResponse(
  overrides: Partial<DecisionAssistantData> = {},
): DecisionAssistantData {
  return {
    mode: "single",
    status: "retrieval_only",
    degraded_reason: "missing_api_key",
    headline_recommendation: "装船前须先取得 PVoC 符合性证书（CoC），不可先装船到港再补证。",
    known_conditions: [
      { key: "destination_country", label: "最终进口国", value: "肯尼亚 (KE)", source: "rule" },
      { key: "product", label: "产品", value: "瓷砖", source: "user" },
    ],
    applicability_scope: {
      summary: "适用于出口至肯尼亚的受控建材产品。",
      countries: [{ code: "KE", name: "肯尼亚" }],
      transit_notes: ["若仅经蒙巴萨港过境前往乌干达，不适用肯尼亚本地清关证书。"],
      review_warnings: ["部分来源待复核。"],
      source_limitations: ["《KEBS 2025 指南》未能直接复核。"],
      boundaries: ["不提供实时港口排队或船期信息。"],
    },
    facts: [
      {
        statement: "受控建材须在装船前完成检验并取得 CoC。",
        country_code: "KE",
        review_warning: "该条目已到复核期。",
        citations: [makeCitation()],
      },
    ],
    open_questions: [
      { key: "hs_code", question: "请确认瓷砖 8 位 HS 编码", why_it_matters: "判断是否属于 PVoC 豁免或强制清单" },
      { key: "certificate_status", question: "是否已提交 IDF 与检验申请？", why_it_matters: "影响出货前排期" },
    ],
    checklist: [
      {
        order: 1,
        action: "向授权检验机构申请 PVoC 装船前检验",
        owner: "出口商/供应商",
        evidence_needed: "商业发票、装箱单、IDF 编号与检测报告",
        blocks_next_step: "未取得 CoC 无法在目的港顺利清关",
        requirement_type: "official_required",
        country_code: "KE",
        citations: [makeCitation()],
      },
    ],
    comparison_rows: [],
    meta: {
      request_id: "req-test-1",
      candidate_count: 1,
      llm_used: false,
      disclaimer: "仅供决策参考，不构成法律或清关保证。",
    },
    ...overrides,
  };
}

afterEach(() => {
  resetCatalogForTests();
  clearDataCache();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

describe("AssistantCitationList", () => {
  it("展开原文依据并展示三类分离日期、ReviewBadge、未核验提示及拦截非安全链接与 XSS", async () => {
    const wrapper = mount(AssistantCitationList, {
      props: {
        citations: [
          makeCitation(),
          makeCitation({ source_id: 2, url: "javascript:alert(1)", published_at: "2026-05-01", effective_from: null }),
        ],
      },
      global: stubGlobal,
    });

    const toggles = wrapper.findAll("[data-evidence-toggle]");
    expect(toggles).toHaveLength(2);
    expect(toggles[0].text()).toBe("展开原文依据");
    expect(wrapper.find("[data-evidence-card]").exists()).toBe(false);

    await toggles[0].trigger("click");
    expect(toggles[0].text()).toBe("收起原文依据");

    const card = wrapper.get("[data-evidence-card]");
    const text = card.text();
    expect(text).toContain("发布日期未注明");
    expect(text).toContain("2026-11-28");
    expect(text).toContain("2026-01-01");
    expect(text).toContain("未能直接复核");
    expect(card.find("[data-review-badge]").text()).toContain("待复核");
    expect(card.find("[data-unverified-note]").exists()).toBe(true);
    // XSS 字符串被转义为纯文本，绝不生成 <script> 或 <img>
    expect(card.element.querySelector("script")).toBeNull();
    expect(card.element.querySelector("img")).toBeNull();

    const extLink = card.find('a[target="_blank"]');
    expect(extLink.attributes("rel")).toBe("noopener noreferrer");
    expect(extLink.attributes("href")).toBe("https://www.kebs.org/pvoc");

    await toggles[1].trigger("click");
    const cards = wrapper.findAll("[data-evidence-card]");
    expect(cards[1].find("[data-unsafe-url]").exists()).toBe(true);
    expect(cards[1].find('a[href^="javascript:"]').exists()).toBe(false);
    expect(cards[1].text()).toContain("生效日期未注明");
  });
});

describe("AssistantOverview", () => {
  it("区分用户自述与规则识别条件、展示降级原因并支持待确认问题跳转", async () => {
    const data = makeAssistantResponse();
    const wrapper = mount(AssistantOverview, { props: { data } });

    expect(wrapper.get("[data-status-banner]").text()).toContain("未配置模型密钥");
    expect(wrapper.get("[data-headline-recommendation]").text()).toContain("PVoC");
    const knownText = wrapper.get("[data-known-conditions]").text();
    expect(knownText).toContain("规则识别");
    expect(knownText).toContain("用户自述");
    expect(wrapper.findAll("[data-open-questions] li")).toHaveLength(2);

    await wrapper.find("[data-jump-condition]").trigger("click");
    expect(wrapper.emitted("jumpToCondition")).toEqual([["hs_code"]]);
  });
});

describe("AssistantChecklistSection", () => {
  it("勾选状态仅保留在内存态且不写入持久化存储，并在清单变更时重置", async () => {
    const baseItem = makeAssistantResponse().checklist[0];
    const items = [
      baseItem,
      { ...baseItem, order: 2, requirement_type: "conditional" as const },
      { ...baseItem, order: 3, requirement_type: "recommended_verify" as const },
    ];
    const wrapper = mount(AssistantChecklistSection, { props: { items }, global: stubGlobal });

    expect(wrapper.text()).toContain("官方明确要求");
    expect(wrapper.text()).toContain("仅特定条件适用");
    expect(wrapper.text()).toContain("助手建议核实");
    expect(wrapper.get("[data-checklist-notice]").text()).toContain("仅代表用户自述，不等于机构已受理或已签发");
    const checkbox = wrapper.get('input[type="checkbox"]');
    await checkbox.setValue(true);
    expect((checkbox.element as HTMLInputElement).checked).toBe(true);
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);

    await wrapper.setProps({ items: [...items] });
    expect((wrapper.get('input[type="checkbox"]').element as HTMLInputElement).checked).toBe(false);
  });
});

describe("AssistantCompareTable", () => {
  it("展示五个固定维度及资料不足单元格状态", () => {
    const wrapper = mount(AssistantCompareTable, {
      props: {
        rows: [
          {
            dimension: "适用范围",
            cells: [
              { country_code: "KE", country_name: "肯尼亚", summary: "适用 KEBS PVoC", status: "supported", citations: [] },
              { country_code: "NG", country_name: "尼日利亚", summary: "资料不足", status: "insufficient_data", citations: [] },
            ],
          },
        ],
      },
      global: stubGlobal,
    });
    expect(wrapper.get('[data-compare-dimension="适用范围"]').text()).toContain("资料不足");
  });
});

describe("AssistantView", () => {
  it("动态读取 catalog.json 国家选项，支持示例填充、重算与 429/503 错误处理", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      void init;
      const url = String(input);
      if (url.includes("/catalog")) {
        return new Response(
          JSON.stringify({
            categories: [],
            countries: [
              { code: "KE", name: "肯尼亚" },
              { code: "ZW", name: "津巴布韦" },
            ],
            paths: [],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/decision-assistant")) {
        return new Response(JSON.stringify({ data: makeAssistantResponse() }), { status: 200 });
      }
      return new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "404", fields: {} } }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/assistant/", component: AssistantView },
        { path: "/e/:slug/", component: { template: "<div />" } },
      ],
    });
    await testRouter.push("/assistant/");
    await testRouter.isReady();

    const wrapper = mount(AssistantView, { global: { plugins: [testRouter] } });
    await flushPromises();

    // 验证国家下拉选项来自动态 catalog（包含任意测试国 ZW）
    const destOptions = wrapper.findAll("#cond-destination option").map((o) => o.attributes("value"));
    expect(destOptions).toContain("ZW");
    expect(destOptions).toContain("KE");

    // 点击示例场景胶囊并提交
    const pills = wrapper.findAll("[data-example-pill]");
    expect(pills).toHaveLength(5);
    await pills[0].trigger("click");
    await wrapper.get("form.assistant-form").trigger("submit");
    await flushPromises();

    expect(wrapper.find("[data-headline-recommendation]").text()).toContain("PVoC");

    // 补充条件并点击按当前条件重新计算
    await wrapper.get("#cond-destination").setValue("ZW");
    await wrapper.get("[data-recalculate]").trigger("click");
    await flushPromises();
    const postCalls = fetchMock.mock.calls.filter(([u]) => String(u).includes("/decision-assistant"));
    expect(postCalls).toHaveLength(2);
    expect(String(postCalls[1][1]?.body)).toContain('"destination_country":"ZW"');

    // 503 服务不可用不得伪装为无依据，且保留输入并提供重试
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({ error: { code: "SERVICE_UNAVAILABLE", message: "数据库暂时不可用", fields: {} } }),
          { status: 503 },
        ),
      ),
    );
    await wrapper.get("[data-recalculate]").trigger("click");
    await flushPromises();
    expect(wrapper.get('[data-assistant-error="service_unavailable"]').text()).toContain("数据库暂时不可用");
    expect(wrapper.find("[data-assistant-retry]").exists()).toBe(true);
    expect((wrapper.get("#assistant-question").element as HTMLTextAreaElement).value).toContain("瓷砖");

    // 比较模式只选 1 国时在前端阻止非法 422 请求
    await wrapper.get('[data-mode-tab="compare"]').trigger("click");
    await wrapper.get("#cond-compare-a").setValue("KE");
    await wrapper.get("form.assistant-form").trigger("submit");
    expect(wrapper.get('[data-assistant-error="validation"]').text()).toContain("同时选择两个不同的国家");
  });

  it("在请求进行中切换模式或应用示例时立即中止在途请求并清除加载态，阻止旧模式响应渲染", async () => {
    const firstDeferred: { resolve: ((res: Response) => void) | null } = { resolve: null };
    let firstSignal: AbortSignal | null | undefined;
    let postCallCount = 0;

    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/catalog")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              categories: [],
              countries: [
                { code: "KE", name: "肯尼亚" },
                { code: "NG", name: "尼日利亚" },
              ],
              paths: [],
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/decision-assistant")) {
        postCallCount += 1;
        if (postCallCount === 1) {
          firstSignal = init?.signal;
          return new Promise<Response>((resolve) => {
            firstDeferred.resolve = resolve;
          });
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              data: makeAssistantResponse({
                mode: "compare",
                status: "answered",
                degraded_reason: null,
                headline_recommendation: "COMPARE_FRESH_HEADLINE",
                comparison_rows: [
                  {
                    dimension: "适用范围",
                    cells: [
                      { country_code: "KE", country_name: "肯尼亚", summary: "KE PVoC", status: "supported", citations: [] },
                      { country_code: "NG", country_name: "尼日利亚", summary: "NG SONCAP", status: "supported", citations: [] },
                    ],
                  },
                ],
              }),
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "404", fields: {} } }), { status: 404 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/assistant/", component: AssistantView },
        { path: "/e/:slug/", component: { template: "<div />" } },
      ],
    });
    await testRouter.push("/assistant/");
    await testRouter.isReady();

    const wrapper = mount(AssistantView, { global: { plugins: [testRouter] } });
    await flushPromises();

    // 1. 在 single 模式发起在途请求
    await wrapper.get("#assistant-question").setValue("肯尼亚瓷砖 PVoC 办理");
    await wrapper.get("form.assistant-form").trigger("submit");
    expect(wrapper.find("[data-assistant-loading]").exists()).toBe(true);
    expect((wrapper.get("[data-assistant-submit]").element as HTMLButtonElement).disabled).toBe(true);
    expect(firstSignal?.aborted).toBe(false);

    // 2. 请求尚未返回时切换到 compare 模式
    await wrapper.get('[data-mode-tab="compare"]').trigger("click");
    expect(firstSignal?.aborted).toBe(true);
    expect(wrapper.find("[data-assistant-loading]").exists()).toBe(false);
    expect((wrapper.get("[data-assistant-submit]").element as HTMLButtonElement).disabled).toBe(false);
    expect(wrapper.get('[data-mode-tab="compare"]').classes()).toContain("is-active");

    // 3. 即使旧 single 响应晚到，也不得渲染到 compare 视图下
    firstDeferred.resolve?.(
      new Response(
        JSON.stringify({
          data: makeAssistantResponse({
            mode: "single",
            headline_recommendation: "STALE_SINGLE_HEADLINE",
          }),
        }),
        { status: 200 },
      ),
    );
    await flushPromises();
    expect(wrapper.find("[data-assistant-results]").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("STALE_SINGLE_HEADLINE");

    // 4. 再在 compare 模式点击示例并提交，确认新请求正常完成
    const compareExamplePill = wrapper.findAll("[data-example-pill]")[2];
    await compareExamplePill.trigger("click");
    await wrapper.get("form.assistant-form").trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-headline-recommendation]").text()).toContain("COMPARE_FRESH_HEADLINE");
    expect(wrapper.find("[data-assistant-compare]").exists()).toBe(true);

    // 5. 在有结果状态下点击另一示例，旧结果应清空且在途新请求可被再次应用示例中止
    const thirdDeferred: { resolve: ((res: Response) => void) | null } = { resolve: null };
    let thirdSignal: AbortSignal | null | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
        thirdSignal = init?.signal;
        return new Promise<Response>((resolve) => {
          thirdDeferred.resolve = resolve;
        });
      }),
    );

    await wrapper.get("form.assistant-form").trigger("submit");
    expect(thirdSignal?.aborted).toBe(false);
    expect(wrapper.find("[data-assistant-submit]").attributes("disabled")).toBeDefined();

    await wrapper.findAll("[data-example-pill]")[0].trigger("click");
    expect(thirdSignal?.aborted).toBe(true);
    expect(wrapper.find("[data-assistant-loading]").exists()).toBe(false);
    expect(wrapper.find("[data-assistant-results]").exists()).toBe(false);
    thirdDeferred.resolve?.(
      new Response(
        JSON.stringify({
          data: makeAssistantResponse({
            mode: "compare",
            headline_recommendation: "STALE_THIRD_HEADLINE",
          }),
        }),
        { status: 200 },
      ),
    );
    await flushPromises();
    expect(wrapper.find("[data-assistant-results]").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("STALE_THIRD_HEADLINE");
  });
});

describe("AssistantCitationList 多段依据折叠", () => {
  it("超过默认条数时只列出前 3 段，附原文预览与来源统计，可展开其余并在数据更新后复位", async () => {
    const citations = Array.from({ length: 7 }, (_, i) =>
      makeCitation({
        source_id: 100 + i,
        title: i < 4 ? "同一来源标题" : "另一来源",
        quote: `**第${i}段**<br>原文内容 | 片段 ${i}`,
      }),
    );
    const wrapper = mount(AssistantCitationList, { props: { citations }, global: stubGlobal });

    expect(wrapper.findAll("[data-evidence-toggle]")).toHaveLength(3);
    expect(wrapper.get("[data-citations-summary]").text()).toContain("7 段");
    expect(wrapper.get("[data-citations-summary]").text()).toContain("2 份来源");
    // 预览去掉 Markdown/HTML 标记，仅作纯文本插值
    const preview = wrapper.findAll("[data-quote-preview]")[0].text();
    expect(preview).toContain("第0段 原文内容 片段 0");
    expect(preview).not.toContain("<br>");
    expect(preview).not.toContain("**");

    const more = wrapper.get("[data-citations-more]");
    expect(more.text()).toContain("其余 4 段");
    expect(more.attributes("aria-expanded")).toBe("false");
    await more.trigger("click");
    expect(wrapper.findAll("[data-evidence-toggle]")).toHaveLength(7);
    expect(wrapper.get("[data-citations-more]").attributes("aria-expanded")).toBe("true");

    await wrapper.setProps({ citations: citations.slice(0, 5) });
    expect(wrapper.findAll("[data-evidence-toggle]")).toHaveLength(3);
  });

  it("条数不超过上限时不显示折叠按钮", () => {
    const wrapper = mount(AssistantCitationList, {
      props: { citations: [makeCitation()] },
      global: stubGlobal,
    });
    expect(wrapper.find("[data-citations-more]").exists()).toBe(false);
    expect(wrapper.find("[data-citations-summary]").exists()).toBe(false);
  });
});

describe("AssistantView 键盘与结果定位", () => {
  it("方向键切换模式（roving tabindex），新结果到达后聚焦结果区并播报简短状态", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/catalog")) {
        return new Response(
          JSON.stringify({ categories: [], countries: [{ code: "KE", name: "肯尼亚" }], paths: [] }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ data: makeAssistantResponse() }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/assistant/", component: AssistantView },
        { path: "/e/:slug/", component: { template: "<div />" } },
      ],
    });
    await testRouter.push("/assistant/");
    await testRouter.isReady();
    const wrapper = mount(AssistantView, { global: { plugins: [testRouter] }, attachTo: document.body });
    await flushPromises();

    const tabs = () => wrapper.findAll("[role=tab]");
    expect(tabs().map((t) => t.attributes("tabindex"))).toEqual(["0", "-1", "-1"]);
    await tabs()[0].trigger("keydown", { key: "ArrowRight" });
    expect(tabs()[1].attributes("aria-selected")).toBe("true");
    expect(tabs().map((t) => t.attributes("tabindex"))).toEqual(["-1", "0", "-1"]);
    expect(document.activeElement).toBe(tabs()[1].element);
    await tabs()[1].trigger("keydown", { key: "End" });
    expect(tabs()[2].attributes("aria-selected")).toBe("true");
    await tabs()[2].trigger("keydown", { key: "ArrowRight" });
    expect(tabs()[0].attributes("aria-selected")).toBe("true");

    await wrapper.get("#assistant-question").setValue("出口瓷砖到肯尼亚需要什么？");
    await wrapper.get("form.assistant-form").trigger("submit");
    await flushPromises();

    const results = wrapper.get("[data-assistant-results]");
    expect(results.attributes("aria-live")).toBeUndefined();
    expect(document.activeElement).toBe(results.element);
    expect(wrapper.get("[data-result-announcement]").text()).toBe("决策建议已更新");
    wrapper.unmount();
  });
});
