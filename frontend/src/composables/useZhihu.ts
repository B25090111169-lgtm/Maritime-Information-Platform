// 知乎面板状态：热榜、需求发现、问题回答摘要、登录态。
// 所有请求都走自己的后端代理；浏览器永远不直连知乎，也没有任何密钥。
import { computed, ref } from "vue";
import { ApiError, api } from "@/api/client";
import type {
  ZhihuAnswerItem,
  ZhihuHotItem,
  ZhihuQuotaGroup,
  ZhihuRecommendItem,
  ZhihuSearchItem,
  ZhihuSessionUser,
} from "@/api/types";

export type ZhihuErrorKind = "not_configured" | "rate_limited" | "upstream" | "validation" | "network";

export interface ZhihuErrorState {
  kind: ZhihuErrorKind;
  message: string;
}

function describe(caught: unknown, fallback: string): ZhihuErrorState {
  if (caught instanceof ApiError) {
    if (caught.status === 503) {
      // 「未接入」和「知乎上没人讨论」是两件事，必须分开告诉用户。
      return {
        kind: "not_configured",
        message: `${caught.message}。这不代表知乎上没有相关讨论。`,
      };
    }
    if (caught.status === 429) {
      return { kind: "rate_limited", message: `${caught.message}（知乎接口有每日额度）。` };
    }
    if (caught.status === 422) {
      return { kind: "validation", message: caught.message || "请求参数不合法。" };
    }
    if (caught.status === 502) {
      return { kind: "upstream", message: caught.message || "知乎接口暂时不可用。" };
    }
    return { kind: "network", message: caught.message || fallback };
  }
  return { kind: "network", message: fallback };
}

function isAbort(caught: unknown): boolean {
  return caught instanceof DOMException && caught.name === "AbortError";
}

export function useZhihu() {
  const hotItems = ref<ZhihuHotItem[]>([]);
  const hotLoading = ref(false);
  const hotError = ref<ZhihuErrorState | null>(null);
  const hotCached = ref(false);
  /** 额度耗尽后返回的过期缓存：可读，但需明确提示不是最新。 */
  const hotStale = ref(false);

  const query = ref("");
  const questions = ref<ZhihuSearchItem[]>([]);
  const searchLoading = ref(false);
  const searchError = ref<ZhihuErrorState | null>(null);
  const searched = ref(false);
  const searchStale = ref(false);

  /** 问题推荐：需求发现的主路径，与站内搜索分属不同额度组。 */
  const recommends = ref<ZhihuRecommendItem[]>([]);
  const recommendLoading = ref(false);
  const recommendError = ref<ZhihuErrorState | null>(null);
  const recommended = ref(false);
  const recommendStale = ref(false);

  const quotaGroups = ref<ZhihuQuotaGroup[]>([]);

  const openQuestionUrl = ref<string | null>(null);
  const answers = ref<ZhihuAnswerItem[]>([]);
  const answersLoading = ref(false);
  const answersError = ref<ZhihuErrorState | null>(null);
  /** 翻页只认后端返回的 next_offset；按条数自算会跳过被过滤的回答。 */
  const nextOffset = ref<number | null>(null);

  const user = ref<ZhihuSessionUser | null>(null);
  const loginAvailable = ref(false);
  const sessionLoading = ref(false);

  let controller: AbortController | null = null;

  const authenticated = computed(() => user.value !== null);
  const hasMoreAnswers = computed(() => nextOffset.value !== null);

  function abort(): void {
    controller?.abort();
    controller = null;
  }

  async function loadHot(limit = 10): Promise<void> {
    hotLoading.value = true;
    hotError.value = null;
    try {
      const data = await api.zhihuHot(limit);
      hotItems.value = data.items;
      hotCached.value = data.cached;
      hotStale.value = data.stale;
    } catch (caught) {
      if (isAbort(caught)) return;
      hotError.value = describe(caught, "无法读取知乎热榜。");
      hotItems.value = [];
    } finally {
      hotLoading.value = false;
    }
  }

  async function loadQuota(): Promise<void> {
    try {
      const data = await api.zhihuQuota();
      quotaGroups.value = data.groups;
    } catch {
      // 额度显示属于辅助信息，读取失败不影响主流程。
      quotaGroups.value = [];
    }
  }

  async function searchQuestions(): Promise<void> {
    const text = query.value.trim();
    if (!text || searchLoading.value) return;
    searchLoading.value = true;
    searchError.value = null;
    answers.value = [];
    openQuestionUrl.value = null;
    try {
      const data = await api.zhihuQuestions(text, 5);
      questions.value = data.items;
      searchStale.value = data.stale;
      searched.value = true;
    } catch (caught) {
      if (isAbort(caught)) return;
      searchError.value = describe(caught, "无法检索知乎内容。");
      questions.value = [];
      searched.value = true;
    } finally {
      searchLoading.value = false;
    }
  }

  async function recommendQuestions(): Promise<void> {
    const text = query.value.trim();
    if (!text || recommendLoading.value) return;
    recommendLoading.value = true;
    recommendError.value = null;
    answers.value = [];
    openQuestionUrl.value = null;
    try {
      const data = await api.zhihuRecommend(text, 5);
      recommends.value = data.items;
      recommendStale.value = data.stale;
      recommended.value = true;
    } catch (caught) {
      if (isAbort(caught)) return;
      recommendError.value = describe(caught, "无法获取问题推荐。");
      recommends.value = [];
      recommended.value = true;
    } finally {
      recommendLoading.value = false;
    }
  }

  async function openAnswers(questionUrl: string): Promise<void> {
    if (answersLoading.value) return;
    answersLoading.value = true;
    answersError.value = null;
    openQuestionUrl.value = questionUrl;
    answers.value = [];
    nextOffset.value = null;
    try {
      const page = await api.zhihuAnswers(questionUrl, 0);
      answers.value = page.items;
      nextOffset.value = page.is_end ? null : page.next_offset;
    } catch (caught) {
      if (isAbort(caught)) return;
      answersError.value = describe(caught, "无法读取该问题下的回答。");
    } finally {
      answersLoading.value = false;
    }
  }

  async function loadMoreAnswers(): Promise<void> {
    const url = openQuestionUrl.value;
    const offset = nextOffset.value;
    if (!url || offset === null || answersLoading.value) return;
    answersLoading.value = true;
    try {
      const page = await api.zhihuAnswers(url, offset);
      answers.value = [...answers.value, ...page.items];
      nextOffset.value = page.is_end ? null : page.next_offset;
    } catch (caught) {
      if (isAbort(caught)) return;
      answersError.value = describe(caught, "无法继续加载回答。");
      nextOffset.value = null;
    } finally {
      answersLoading.value = false;
    }
  }

  function closeAnswers(): void {
    openQuestionUrl.value = null;
    answers.value = [];
    answersError.value = null;
    nextOffset.value = null;
  }

  async function loadSession(): Promise<void> {
    sessionLoading.value = true;
    try {
      const state = await api.zhihuSession();
      user.value = state.user;
      loginAvailable.value = state.login_available;
    } catch {
      // 登录态读取失败只意味着「当前未登录」，不该阻塞页面其余内容。
      user.value = null;
      loginAvailable.value = false;
    } finally {
      sessionLoading.value = false;
    }
  }

  function login(): void {
    // 整页跳转：授权与回调都发生在后端域名上，前端无法用 XHR 完成。
    window.location.assign(api.zhihuLoginUrl());
  }

  async function logout(): Promise<void> {
    try {
      await api.zhihuLogout();
    } catch {
      // 退出失败也先清本地状态，避免界面显示为已登录。
    }
    user.value = null;
  }

  return {
    hotItems,
    hotLoading,
    hotError,
    hotCached,
    hotStale,
    query,
    questions,
    searchLoading,
    searchError,
    searchStale,
    recommends,
    recommendLoading,
    recommendError,
    recommended,
    recommendStale,
    quotaGroups,
    loadQuota,
    recommendQuestions,
    searched,
    openQuestionUrl,
    answers,
    answersLoading,
    answersError,
    hasMoreAnswers,
    user,
    authenticated,
    loginAvailable,
    sessionLoading,
    loadHot,
    searchQuestions,
    openAnswers,
    loadMoreAnswers,
    closeAnswers,
    loadSession,
    login,
    logout,
    abort,
  };
}
