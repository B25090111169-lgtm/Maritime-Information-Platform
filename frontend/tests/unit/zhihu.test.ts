import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import type { ZhihuHotList, ZhihuSearchResult, ZhihuSessionState } from "@/api/types";
import { useZhihu } from "@/composables/useZhihu";
import ZhihuView from "@/views/ZhihuView.vue";

function hotPayload(): ZhihuHotList {
  return {
    items: [
      {
        title: "建材出口非洲要注意什么？",
        url: "https://www.zhihu.com/question/1",
        summary: "装运前认证是关键",
        thumbnail_url: null,
        is_official: false,
      },
    ],
    source: "zhihu_hot_list",
    is_official_source: false,
    cached: false,
    stale: false,
  };
}

function searchPayload(): ZhihuSearchResult {
  return {
    query: "肯尼亚 PVoC 认证",
    items: [
      {
        title: "肯尼亚 PVoC 要多久？",
        url: "https://www.zhihu.com/question/2",
        content_type: "Answer",
        excerpt: "一般需要若干工作日",
        author_name: "某用户",
        vote_up_count: 12,
        comment_count: 3,
        is_official: false,
      },
    ],
    source: "zhihu_search",
    is_official_source: false,
    cached: false,
    stale: false,
  };
}

function sessionPayload(overrides: Partial<ZhihuSessionState> = {}): ZhihuSessionState {
  return { authenticated: false, login_available: false, user: null, ...overrides };
}

function stubFetch(handler: (url: string, init?: RequestInit) => Response) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
    handler(String(input), init),
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

function ok(body: unknown): Response {
  return new Response(JSON.stringify({ data: body }), { status: 200 });
}

function apiError(status: number, code: string, message: string): Response {
  return new Response(JSON.stringify({ error: { code, message, fields: {} } }), { status });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useZhihu", () => {
  it("加载热榜并标记缓存状态", async () => {
    stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok({ ...hotPayload(), cached: true });
      return apiError(404, "NOT_FOUND", "404");
    });
    const zhihu = useZhihu();
    await zhihu.loadHot(10);
    expect(zhihu.hotItems.value).toHaveLength(1);
    expect(zhihu.hotCached.value).toBe(true);
    expect(zhihu.hotError.value).toBeNull();
  });

  it("503 区分为“未接入”，并明确不是“知乎没人讨论”", async () => {
    stubFetch(() => apiError(503, "SERVICE_UNAVAILABLE", "未配置知乎 Access Secret"));
    const zhihu = useZhihu();
    await zhihu.loadHot(10);
    expect(zhihu.hotError.value?.kind).toBe("not_configured");
    expect(zhihu.hotError.value?.message).toContain("不代表知乎上没有相关讨论");
    expect(zhihu.hotItems.value).toEqual([]);
  });

  it("429 映射为额度提示，且不自动重试", async () => {
    const mock = stubFetch(() => apiError(429, "RATE_LIMITED", "知乎接口达到频率或额度上限"));
    const zhihu = useZhihu();
    zhihu.query.value = "肯尼亚 PVoC";
    await zhihu.searchQuestions();
    expect(zhihu.searchError.value?.kind).toBe("rate_limited");
    // 重试只会更快烧完每日额度，所以这里必须只请求一次。
    expect(mock.mock.calls.filter(([u]) => String(u).includes("/zhihu/questions"))).toHaveLength(1);
  });

  it("空关键词不发请求", async () => {
    const mock = stubFetch(() => ok(searchPayload()));
    const zhihu = useZhihu();
    zhihu.query.value = "   ";
    await zhihu.searchQuestions();
    expect(mock).not.toHaveBeenCalled();
  });

  it("回答翻页只使用 next_offset，is_end 后停止", async () => {
    const calls: string[] = [];
    stubFetch((url) => {
      if (!url.includes("/zhihu/answers")) return apiError(404, "NOT_FOUND", "404");
      calls.push(url);
      if (calls.length === 1) {
        return ok({
          items: [{ summary: "第一页", url: null, is_official: false }],
          next_offset: 20,
          is_end: false,
          source: "zhihu_question_answers",
          is_official_source: false,
        });
      }
      return ok({
        items: [{ summary: "第二页", url: null, is_official: false }],
        next_offset: null,
        is_end: true,
        source: "zhihu_question_answers",
        is_official_source: false,
      });
    });

    const zhihu = useZhihu();
    await zhihu.openAnswers("https://www.zhihu.com/question/2");
    expect(zhihu.hasMoreAnswers.value).toBe(true);
    expect(calls[0]).toContain("offset=0");

    await zhihu.loadMoreAnswers();
    // 第二页偏移必须来自后端返回的 20，而不是按已有条数推算。
    expect(calls[1]).toContain("offset=20");
    expect(zhihu.answers.value).toHaveLength(2);
    expect(zhihu.hasMoreAnswers.value).toBe(false);

    await zhihu.loadMoreAnswers();
    expect(calls).toHaveLength(2);
  });

  it("登录态读取失败时按未登录处理，不抛错", async () => {
    stubFetch(() => apiError(500, "UNEXPECTED_ERROR", "boom"));
    const zhihu = useZhihu();
    await zhihu.loadSession();
    expect(zhihu.authenticated.value).toBe(false);
    expect(zhihu.loginAvailable.value).toBe(false);
  });

  it("退出登录即使请求失败也会清空本地身份", async () => {
    stubFetch((url) => {
      if (url.includes("/auth/zhihu/me")) {
        return ok(
          sessionPayload({
            authenticated: true,
            login_available: true,
            user: {
              uid: "969570047710216200",
              name: "测试用户",
              avatar_url: null,
              expires_at: Math.floor(Date.now() / 1000) + 3600,
            },
          }),
        );
      }
      return apiError(500, "UNEXPECTED_ERROR", "boom");
    });
    const zhihu = useZhihu();
    await zhihu.loadSession();
    expect(zhihu.authenticated.value).toBe(true);
    // uid 必须是字符串：int64 在 JSON.parse 里会丢精度。
    expect(zhihu.user.value?.uid).toBe("969570047710216200");

    await zhihu.logout();
    expect(zhihu.authenticated.value).toBe(false);
  });
});

describe("ZhihuView", () => {
  async function mountView() {
    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/zhihu/", component: ZhihuView }],
    });
    await testRouter.push("/zhihu/");
    await testRouter.isReady();
    const wrapper = mount(ZhihuView, { global: { plugins: [testRouter] } });
    await flushPromises();
    return wrapper;
  }

  it("渲染边界声明、热榜与登录不可用提示", async () => {
    stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok(hotPayload());
      if (url.includes("/auth/zhihu/me")) return ok(sessionPayload());
      return apiError(404, "NOT_FOUND", "404");
    });

    const wrapper = await mountView();
    const boundary = wrapper.get("[data-zhihu-boundary]").text();
    expect(boundary).toContain("不是官方要求");
    expect(boundary).toContain("不构成合规依据");

    expect(wrapper.findAll("[data-zhihu-hot-item]")).toHaveLength(1);
    expect(wrapper.find("[data-zhihu-login-unavailable]").exists()).toBe(true);
    expect(wrapper.find("[data-zhihu-login]").exists()).toBe(false);
  });

  it("检索后展示问题列表，每条带“社区讨论”标签", async () => {
    const mock = stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok(hotPayload());
      if (url.includes("/auth/zhihu/me")) return ok(sessionPayload());
      if (url.includes("/zhihu/questions")) return ok(searchPayload());
      return apiError(404, "NOT_FOUND", "404");
    });

    const wrapper = await mountView();
    await wrapper.get("[data-zhihu-query]").setValue("肯尼亚 PVoC 认证");
    await wrapper.get("form.zhihu-search-form").trigger("submit");
    await flushPromises();

    const cards = wrapper.findAll("[data-zhihu-question]");
    expect(cards).toHaveLength(1);
    expect(cards[0].text()).toContain("社区讨论");
    const link = cards[0].get("a");
    expect(link.attributes("rel")).toContain("nofollow");
    expect(link.attributes("target")).toBe("_blank");

    const searchCalls = mock.mock.calls.filter(([u]) => String(u).includes("/zhihu/questions"));
    expect(searchCalls).toHaveLength(1);
    // 会话 cookie 必须随请求发送，否则登录态无法生效。
    expect((searchCalls[0][1] as RequestInit)?.credentials).toBe("include");
  });

  it("已登录时显示昵称、过期提示和退出按钮", async () => {
    stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok(hotPayload());
      if (url.includes("/auth/zhihu/me")) {
        return ok(
          sessionPayload({
            authenticated: true,
            login_available: true,
            user: {
              uid: "969570047710216200",
              name: "测试用户",
              avatar_url: "https://pic1.zhimg.com/a.jpg",
              expires_at: Math.floor(Date.now() / 1000) + 1800,
            },
          }),
        );
      }
      return apiError(404, "NOT_FOUND", "404");
    });

    const wrapper = await mountView();
    expect(wrapper.get("[data-zhihu-user-name]").text()).toBe("测试用户");
    expect(wrapper.get("[data-zhihu-user-expiry]").text()).toContain("分钟后过期");
    expect(wrapper.find("[data-zhihu-logout]").exists()).toBe(true);
    // 知乎头像外链需要 no-referrer，否则可能被 403。
    expect(wrapper.get(".zhihu-session__avatar").attributes("referrerpolicy")).toBe("no-referrer");
  });
});

describe("知乎推荐与额度", () => {
  it("推荐接口独立于站内搜索，各自渲染", async () => {
    const mock = stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok({ ...hotPayload(), cached: true, stale: true });
      if (url.includes("/auth/zhihu/me")) return ok(sessionPayload());
      if (url.includes("/zhihu/quota")) {
        return ok({
          groups: [
            { api_id: "hot_list", name: "热榜", total: 2, used: 1, remaining: 1 },
            { api_id: "question_discovery", name: "问题发现", total: 10, used: 2, remaining: 8 },
          ],
          cached: false,
        });
      }
      if (url.includes("/zhihu/recommend")) {
        return ok({
          query: "肯尼亚 PVoC",
          items: [
            {
              title: "外贸出口非洲好做吗？",
              url: "https://www.zhihu.com/question/9",
              is_official: false,
            },
          ],
          source: "zhihu_question_recommendations",
          is_official_source: false,
          cached: false,
          stale: false,
        });
      }
      if (url.includes("/zhihu/questions")) return ok({ ...searchPayload(), stale: false });
      return apiError(404, "NOT_FOUND", "404");
    });

    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/zhihu/", component: ZhihuView }],
    });
    await testRouter.push("/zhihu/");
    await testRouter.isReady();
    const wrapper = mount(ZhihuView, { global: { plugins: [testRouter] } });
    await flushPromises();

    // 额度条：热榜 1/2 必须可见，否则用户会以为页面坏了
    const quota = wrapper.findAll("[data-zhihu-quota-item]");
    expect(quota).toHaveLength(2);
    expect(quota[0].text()).toContain("热榜");
    expect(quota[0].text()).toContain("1 / 2");

    // stale 热榜要明确提示不是最新
    expect(wrapper.get("[data-zhihu-hot-cached]").text()).toContain("额度用尽");

    await wrapper.get("[data-zhihu-query]").setValue("肯尼亚 PVoC");
    await wrapper.get("[data-zhihu-recommend]").trigger("click");
    await flushPromises();

    const recommends = wrapper.findAll("[data-zhihu-recommend-item]");
    expect(recommends).toHaveLength(1);
    expect(recommends[0].text()).toContain("外贸出口非洲好做吗");

    const recommendCalls = mock.mock.calls.filter(([u]) => String(u).includes("/zhihu/recommend"));
    expect(recommendCalls).toHaveLength(1);
    expect(String(recommendCalls[0][0])).toContain("q=");
    // 站内搜索不应被连带调用
    expect(mock.mock.calls.filter(([u]) => String(u).includes("/zhihu/questions"))).toHaveLength(0);
  });

  it("额度读取失败不影响主流程", async () => {
    stubFetch((url) => {
      if (url.includes("/zhihu/hot")) return ok({ ...hotPayload(), stale: false });
      if (url.includes("/auth/zhihu/me")) return ok(sessionPayload());
      return apiError(502, "UPSTREAM_ERROR", "知乎接口暂时不可用");
    });

    const testRouter = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/zhihu/", component: ZhihuView }],
    });
    await testRouter.push("/zhihu/");
    await testRouter.isReady();
    const wrapper = mount(ZhihuView, { global: { plugins: [testRouter] } });
    await flushPromises();

    expect(wrapper.find("[data-zhihu-quota]").exists()).toBe(false);
    expect(wrapper.findAll("[data-zhihu-hot-item]")).toHaveLength(1);
  });
});
