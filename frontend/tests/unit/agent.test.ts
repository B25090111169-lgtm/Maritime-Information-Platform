import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import type { DecisionAgentTurn, DecisionAssistantData } from "@/api/types";
import AgentStepsTimeline from "@/components/AgentStepsTimeline.vue";

function makeData(overrides: Partial<DecisionAssistantData> = {}): DecisionAssistantData {
  return {
    mode: "single",
    status: "answered",
    degraded_reason: null,
    headline_recommendation: "请先核定 HS 编码是否落入 PVoC 受管清单。",
    known_conditions: [],
    applicability_scope: {
      summary: "已按最终进口国 肯尼亚 (KE) 检索。",
      countries: [{ code: "KE", name: "肯尼亚" }],
      transit_notes: [],
      review_warnings: [],
      source_limitations: [],
      boundaries: [],
    },
    facts: [
      {
        statement: "受管建材出口前须取得 CoC。",
        country_code: "KE",
        review_warning: null,
        citations: [],
      },
    ],
    open_questions: [],
    checklist: [],
    comparison_rows: [],
    meta: {
      request_id: "req-1",
      candidate_count: 2,
      llm_used: true,
      disclaimer: "本工具不构成法律、税务或清关意见。",
    },
    ...overrides,
  };
}

function makeTurn(overrides: Partial<DecisionAgentTurn> = {}): DecisionAgentTurn {
  return {
    status: "answered",
    state: "token-1",
    steps: [{ index: 1, tool: "search_entries", added: 2, total: 2, note: null }],
    data: makeData(),
    ...overrides,
  };
}

/** 对话模式开关在模块加载时求值，因此每个用例都重新导入被测模块。 */
async function loadWithAgentEnabled(enabled: boolean) {
  vi.stubEnv("VITE_AGENT_ENABLED", enabled ? "true" : "");
  vi.resetModules();
  const client = await import("@/api/client");
  const composable = await import("@/composables/useDecisionAgent");
  const view = await import("@/views/AssistantView.vue");
  const catalog = await import("@/composables/useCatalog");
  client.clearDataCache();
  catalog.resetCatalogForTests();
  return { client, composable, AssistantView: view.default };
}

function stubFetch(handler: (url: string, init?: RequestInit) => Response) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
    handler(String(input), init),
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("AgentStepsTimeline", () => {
  it("按工具名展示检索轨迹，失败步骤显示原因", () => {
    const wrapper = mount(AgentStepsTimeline, {
      props: {
        steps: [
          { index: 1, tool: "search_entries", added: 2, total: 2, note: null },
          { index: 2, tool: "get_entry", added: 0, total: 2, note: "执行失败" },
        ],
      },
    });
    const items = wrapper.findAll("[data-agent-step]");
    expect(items).toHaveLength(2);
    expect(items[0].text()).toContain("按国家检索知识库");
    expect(items[0].text()).toContain("新增 2 条 · 台账 2 条");
    expect(items[1].text()).toContain("执行失败");
  });

  it("没有步骤时不渲染任何内容", () => {
    const wrapper = mount(AgentStepsTimeline, { props: { steps: [] } });
    expect(wrapper.find("[data-agent-steps]").exists()).toBe(false);
  });
});

describe("useDecisionAgent", () => {
  it("逐轮追加消息，并把上一轮状态令牌原样回传", async () => {
    const { composable } = await loadWithAgentEnabled(true);
    const calls: Array<string | undefined> = [];
    stubFetch((url, init) => {
      if (!url.includes("/decision-agent")) {
        return new Response("{}", { status: 404 });
      }
      calls.push(String(init?.body));
      return new Response(
        JSON.stringify({ data: makeTurn({ state: `token-${calls.length}` }) }),
        { status: 200 },
      );
    });

    const agent = composable.useDecisionAgent();
    await agent.send("瓷砖出口肯尼亚需要什么手续？");
    expect(agent.messages.value.map((m) => m.role)).toEqual(["user", "agent"]);
    expect(agent.stateToken.value).toBe("token-1");

    await agent.send("费用呢？");
    expect(agent.messages.value).toHaveLength(4);
    expect(agent.stateToken.value).toBe("token-2");
    expect(JSON.parse(calls[0]!).state).toBeNull();
    expect(JSON.parse(calls[1]!).state).toBe("token-1");

    agent.reset();
    expect(agent.messages.value).toEqual([]);
    expect(agent.stateToken.value).toBeNull();
  });

  it("429 保留对话内容且不追加空结果，重试不重复用户消息", async () => {
    const { composable } = await loadWithAgentEnabled(true);
    let attempt = 0;
    stubFetch((url) => {
      if (!url.includes("/decision-agent")) return new Response("{}", { status: 404 });
      attempt += 1;
      if (attempt === 1) {
        return new Response(
          JSON.stringify({
            error: { code: "RATE_LIMITED", message: "对话请求过于频繁，请稍后再试", fields: {} },
          }),
          { status: 429 },
        );
      }
      return new Response(JSON.stringify({ data: makeTurn() }), { status: 200 });
    });

    const agent = composable.useDecisionAgent();
    await agent.send("瓷砖出口肯尼亚需要什么手续？");
    expect(agent.errorState.value?.kind).toBe("rate_limited");
    expect(agent.messages.value.map((m) => m.role)).toEqual(["user"]);

    await agent.retry();
    expect(agent.errorState.value).toBeNull();
    expect(agent.messages.value.map((m) => m.role)).toEqual(["user", "agent"]);
  });
});

describe("AssistantView 对话模式", () => {
  async function mountView(enabled: boolean) {
    const loaded = await loadWithAgentEnabled(enabled);
    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/assistant/", component: loaded.AssistantView },
        { path: "/e/:slug/", component: { template: "<div />" } },
      ],
    });
    await testRouter.push("/assistant/");
    await testRouter.isReady();
    const wrapper = mount(loaded.AssistantView, { global: { plugins: [testRouter] } });
    await flushPromises();
    return wrapper;
  }

  it("开关关闭时页面只有表单模式", async () => {
    stubFetch(() => new Response(JSON.stringify({ categories: [], countries: [], paths: [] }), { status: 200 }));
    const wrapper = await mountView(false);
    expect(wrapper.find("[data-uimode-chat]").exists()).toBe(false);
    expect(wrapper.find("form.assistant-form").exists()).toBe(true);
  });

  it("开关开启后可切到对话模式，渲染检索轨迹并复用结果组件", async () => {
    const fetchMock = stubFetch((url) => {
      if (url.includes("/decision-agent")) {
        return new Response(JSON.stringify({ data: makeTurn() }), { status: 200 });
      }
      return new Response(
        JSON.stringify({ categories: [], countries: [{ code: "KE", name: "肯尼亚" }], paths: [] }),
        { status: 200 },
      );
    });

    const wrapper = await mountView(true);
    await wrapper.get("[data-uimode-chat]").trigger("click");
    await flushPromises();
    expect(wrapper.find("[data-agent-empty]").exists()).toBe(true);
    // 对话模式不支持双国比较：该模式标签被禁用。
    expect(wrapper.get('[data-mode-tab="compare"]').attributes("disabled")).toBeDefined();

    await wrapper.get("#agent-message").setValue("瓷砖出口肯尼亚，订舱阶段需要办什么？");
    await wrapper.get("form.agent-chat-form").trigger("submit");
    await flushPromises();

    const posts = fetchMock.mock.calls.filter(([u]) => String(u).includes("/decision-agent"));
    expect(posts).toHaveLength(1);
    expect(JSON.parse(String(posts[0][1]?.body)).mode).toBe("single");

    expect(wrapper.findAll('[data-agent-role="user"]')).toHaveLength(1);
    expect(wrapper.get('[data-agent-status="answered"]').text()).toContain("已按原文依据");
    expect(wrapper.get("[data-agent-step]").text()).toContain("按国家检索知识库");
    // 结果区仍由表单模式那套组件渲染。
    expect(wrapper.get("[data-headline-recommendation]").text()).toContain("PVoC");
    expect(wrapper.find("[data-assistant-facts]").exists()).toBe(true);
  });
});
