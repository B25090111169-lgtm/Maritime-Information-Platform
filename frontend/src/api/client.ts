// 静态数据客户端：GitHub Pages 没有后端，构建时由 backend/app/export_static.py
// 把 /api/v1 的返回导出成 JSON（public/data/）。这里保持与原 API 客户端相同的
// 方法签名和返回结构，列表筛选、分页与搜索在浏览器内按后端同样的规则计算。

import type {
  ApiErrorBody,
  CatalogData,
  ChangeRecord,
  CountryControl,
  CountryData,
  DecisionAgentRequest,
  DecisionAgentTurn,
  DecisionAssistantData,
  DecisionAssistantRequest,
  EntryCard,
  EntryDetail,
  EntryListData,
  ExcerptSegment,
  Facets,
  HomeData,
  Page,
  PathData,
  PolicyFeed,
  PortCard,
  PortDetail,
  ProviderData,
  SearchData,
  SearchHit,
  SourceRecordWithEntry,
  StatsData,
  ZhihuAnswerPage,
  ZhihuHotList,
  ZhihuQuota,
  ZhihuRecommendResult,
  ZhihuSearchResult,
  ZhihuSessionState,
} from "./types";

/** 静态数据根目录，跟随 Vite 的 base（GitHub Pages 子路径）。 */
export const DATA_BASE = `${import.meta.env.BASE_URL}data`;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string>;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.fields = body.fields ?? {};
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }
}

function notFound(message: string): ApiError {
  return new ApiError(404, { code: "NOT_FOUND", message, fields: {} });
}

export type QueryValue = string | number | boolean | null | undefined;

export function buildQuery(params: object): string {
  const search = new URLSearchParams();
  for (const [key, raw] of Object.entries(params)) {
    const value = raw as QueryValue;
    if (value === null || value === undefined || value === "") continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

const cache = new Map<string, Promise<unknown>>();

/** 读取一份静态 JSON；同一文件只请求一次。404 转成站内 404。 */
export async function loadJson<T>(file: string, signal?: AbortSignal): Promise<T> {
  let pending = cache.get(file) as Promise<T> | undefined;
  if (!pending) {
    pending = (async () => {
      const response = await fetch(`${DATA_BASE}/${file}`, {
        headers: { accept: "application/json" },
      });
      if (response.status === 404) throw notFound("内容不存在或未公开");
      if (!response.ok) {
        throw new ApiError(response.status, {
          code: "UNEXPECTED_ERROR",
          message: "内容读取失败",
          fields: {},
        });
      }
      try {
        return (await response.json()) as T;
      } catch {
        throw new ApiError(response.status, {
          code: "UNEXPECTED_PAYLOAD",
          message: "数据格式不正确",
          fields: {},
        });
      }
    })();
    cache.set(file, pending);
    pending.catch(() => cache.delete(file));
  }
  const result = await pending;
  if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  return result;
}

/** 测试用：清空内存缓存。 */
export function clearDataCache(): void {
  cache.clear();
}

// ---------- 浏览器内筛选与搜索（规则对齐 backend/app/services） ----------

interface IndexRow {
  card: EntryCard;
  text: { body: string; scope: string; steps_search: string; steps: string; sources: string };
}

interface EntryIndex {
  today: string;
  entries: IndexRow[];
  facets: Record<string, Facets>;
}

export interface EntryQuery {
  category?: string | null;
  country?: string | null;
  industry?: string | null;
  audience?: string | null;
  cost?: string | null;
  updated?: string | null;
  page?: number;
  page_size?: number;
}

export interface ProviderQuery {
  country?: string | null;
  service?: string | null;
}

const MAX_QUERY_CHARS = 120;
const MAX_QUERY_TOKENS = 12;

/** NFKC + 小写，近似后端的 NFKC + casefold。 */
export function normalize(value: string): string {
  return value.normalize("NFKC").toLowerCase();
}

export function tokenizeQuery(raw: string): string[] {
  const normalised = normalize(raw ?? "").split(/\s+/).filter(Boolean).join(" ");
  const invalid = (message: string) =>
    new ApiError(422, { code: "VALIDATION_ERROR", message, fields: { q: message } });
  if (normalised.length > MAX_QUERY_CHARS) throw invalid("查询词过长");
  const tokens = normalised ? normalised.split(" ") : [];
  if (tokens.length > MAX_QUERY_TOKENS) throw invalid("查询词包含过多分词");
  return tokens;
}

function daysBefore(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(Date.UTC(y!, m! - 1, d!));
  date.setUTCDate(date.getUTCDate() - days);
  return date.toISOString().slice(0, 10);
}

function filterRows(index: EntryIndex, query: EntryQuery): IndexRow[] {
  const category = query.category || null;
  if (category !== null && !(category in index.facets)) {
    throw notFound(`分类 ${category} 不存在`);
  }
  const country = (query.country ?? "").trim().toUpperCase();
  const updated = query.updated && query.updated !== "all" ? Number(query.updated) : null;
  const since = updated === null ? null : daysBefore(index.today, updated);
  return index.entries.filter(({ card }) => {
    if (category !== null && card.category.slug !== category) return false;
    if (country && !card.countries.includes(country)) return false;
    if (query.industry && !card.industries.includes(query.industry)) return false;
    if (query.audience && !card.audience.includes(query.audience)) return false;
    if (query.cost && card.cost_kind !== query.cost) return false;
    if (since !== null && card.last_verified < since) return false;
    return true;
  });
}

function paginate<T>(items: T[], page = 1, pageSize = 20): Page<T> {
  const start = (page - 1) * pageSize;
  return { items: items.slice(start, start + pageSize), total: items.length, page, page_size: pageSize };
}

function findTokenSpan(text: string, token: string): [number, number] | null {
  if (!token) return null;
  const lowered = text.toLowerCase();
  const index = lowered.indexOf(token);
  if (index !== -1 && lowered.length === text.length) return [index, index + token.length];
  // 逐字符归一化以把偏移映射回原文（全角字符等）。
  let joined = "";
  const offsets: number[] = [];
  Array.from(text).forEach((char, position) => {
    const n = normalize(char);
    joined += n;
    for (let i = 0; i < n.length; i += 1) offsets.push(position);
  });
  const found = joined.indexOf(token);
  if (found === -1) return null;
  const chars = Array.from(text);
  const startChar = offsets[found]!;
  const endChar = offsets[found + token.length - 1]! + 1;
  const start = chars.slice(0, startChar).join("").length;
  const end = chars.slice(0, endChar).join("").length;
  return [start, end];
}

function excerpt(row: IndexRow, tokens: string[]): ExcerptSegment[] {
  const candidates = [row.card.summary, row.text.body, row.text.steps, row.text.sources];
  for (const token of tokens) {
    for (const text of candidates) {
      const span = findTokenSpan(text, token);
      if (!span) continue;
      const [start, end] = span;
      const left = Math.max(0, start - 40);
      const right = Math.min(text.length, end + 80);
      const segments: ExcerptSegment[] = [
        { text: `${left > 0 ? "…" : ""}${text.slice(left, start)}`, matched: false },
        { text: text.slice(start, end), matched: true },
        { text: `${text.slice(end, right)}${right < text.length ? "…" : ""}`, matched: false },
      ];
      return segments.filter((segment) => segment.text);
    }
  }
  const summary = row.card.summary;
  const trimmed = summary.slice(0, 120) + (summary.length > 120 ? "…" : "");
  return trimmed ? [{ text: trimmed, matched: false }] : [];
}

export function searchRows(rows: IndexRow[], tokens: string[]): IndexRow[] {
  const scored: { row: IndexRow; title: number; summary: number }[] = [];
  for (const row of rows) {
    const title = normalize(row.card.title);
    const summary = normalize(row.card.summary);
    const rest = normalize(
      [row.text.body, row.text.scope, row.text.steps_search, row.text.sources].join(" "),
    );
    let titleHits = 0;
    let summaryHits = 0;
    let ok = true;
    for (const token of tokens) {
      if (title.includes(token)) titleHits += 1;
      else if (summary.includes(token)) summaryHits += 1;
      else if (!rest.includes(token)) {
        ok = false;
        break;
      }
    }
    if (ok) scored.push({ row, title: titleHits, summary: summaryHits });
  }
  scored.sort(
    (a, b) =>
      b.title - a.title ||
      b.summary - a.summary ||
      (a.row.card.last_verified < b.row.card.last_verified ? 1 : a.row.card.last_verified > b.row.card.last_verified ? -1 : 0) ||
      (a.row.card.slug < b.row.card.slug ? -1 : a.row.card.slug > b.row.card.slug ? 1 : 0),
  );
  return scored.map((item) => item.row);
}

// ---------------------------------------------------------------- 决策助手（唯一需要实时后端的接口）
// 静态站无法回答问题：决策助手调用独立部署的后端（Render）。地址在构建时由
// VITE_ASSISTANT_API_BASE 注入，例如 https://abm-assistant.onrender.com；
// 未配置时开发环境走 Vite 代理（/api → 127.0.0.1:8000），线上构建则提示“尚未接入后端”。
export const ASSISTANT_API_BASE = (
  (import.meta.env.VITE_ASSISTANT_API_BASE as string | undefined) ?? ""
)
  .trim()
  .replace(/\/+$/, "");

export const ASSISTANT_AVAILABLE = Boolean(ASSISTANT_API_BASE) || !import.meta.env.PROD;

// 对话模式由独立的构建开关控制：后端 DECISION_AGENT_ENABLED 与前端
// VITE_AGENT_ENABLED 分开灰度，关闭时 /assistant/ 与纯表单模式完全一致。
export const AGENT_ENABLED =
  ASSISTANT_AVAILABLE &&
  ["1", "true", "yes", "on"].includes(
    ((import.meta.env.VITE_AGENT_ENABLED as string | undefined) ?? "").trim().toLowerCase(),
  );

// 知乎接口与决策助手共用这个后端：静态站没有任何能安全存放 Access Secret
// 的位置，所以浏览器只打自己的 /api/v1/*，密钥只存在于后端环境变量。
// credentials: "include" 是知乎登录所必需的——会话在 HttpOnly cookie 里。
async function callAssistant<T>(
  method: "GET" | "POST",
  path: string,
  input: unknown,
  signal?: AbortSignal,
): Promise<T> {
  if (!ASSISTANT_AVAILABLE) {
    throw new ApiError(503, {
      code: "ASSISTANT_NOT_CONFIGURED",
      message: "决策助手后端尚未接入",
      fields: {},
    });
  }
  const response = await fetch(`${ASSISTANT_API_BASE}${path}`, {
    method,
    headers:
      method === "POST"
        ? { accept: "application/json", "content-type": "application/json" }
        : { accept: "application/json" },
    body: method === "POST" ? JSON.stringify(input) : undefined,
    credentials: "include",
    signal,
  });
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const body = (payload as { error?: ApiErrorBody } | null)?.error;
    throw new ApiError(
      response.status,
      body ?? { code: "UNEXPECTED_ERROR", message: "请求失败", fields: {} },
    );
  }
  // 204 无正文（例如退出登录）属于成功，不能当成格式错误。
  if (response.status === 204) {
    return null as T;
  }
  const data = (payload as { data?: T } | null)?.data;
  if (data === undefined) {
    throw new ApiError(response.status, {
      code: "UNEXPECTED_PAYLOAD",
      message: "后端返回格式不正确",
      fields: {},
    });
  }
  return data;
}

const postAssistant = <T>(path: string, input: unknown, signal?: AbortSignal) =>
  callAssistant<T>("POST", path, input, signal);

const getAssistant = <T>(path: string, signal?: AbortSignal) =>
  callAssistant<T>("GET", path, undefined, signal);

// 出海内容本地化的 AI 改写，同样走决策助手的后端；后端未配大模型密钥时返回 503。
export interface LocalizeAiRequest {
  country: string;
  lang: "en" | "fr" | "pt";
  format: "page" | "social" | "whatsapp";
  source: string;
  draft: string;
}
export interface LocalizeAiResult {
  mode: "ai";
  title: string;
  body: string;
  flags: { phrase: string; why: string; suggest: string }[];
}

export async function postLocalize(input: LocalizeAiRequest, signal?: AbortSignal): Promise<LocalizeAiResult> {
  if (!ASSISTANT_AVAILABLE) {
    throw new ApiError(503, { code: "LOCALIZE_AI_DISABLED", message: "AI 改写尚未接入后端", fields: {} });
  }
  const response = await fetch(`${ASSISTANT_API_BASE}/api/v1/localize`, {
    method: "POST",
    headers: { accept: "application/json", "content-type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const body = (payload as { error?: ApiErrorBody } | null)?.error;
    throw new ApiError(response.status, body ?? { code: "UNEXPECTED_ERROR", message: "AI 改写请求失败", fields: {} });
  }
  const data = (payload as { data?: LocalizeAiResult } | null)?.data;
  if (!data) {
    throw new ApiError(response.status, { code: "UNEXPECTED_PAYLOAD", message: "AI 改写返回格式不正确", fields: {} });
  }
  return data;
}

const index = (signal?: AbortSignal) => loadJson<EntryIndex>("index.json", signal);

function safeSegment(value: string): string {
  return encodeURIComponent(value);
}

export const api = {
  health: async (signal?: AbortSignal) => {
    await loadJson("meta.json", signal);
    return { status: "ok" };
  },
  home: (signal?: AbortSignal) => loadJson<HomeData>("home.json", signal),
  catalog: (signal?: AbortSignal) => loadJson<CatalogData>("catalog.json", signal),
  entries: async (query: EntryQuery, signal?: AbortSignal): Promise<EntryListData> => {
    const data = await index(signal);
    const rows = filterRows(data, query);
    const page = paginate(rows.map((row) => row.card), query.page, query.page_size);
    return { ...page, facets: data.facets[query.category || ""]! };
  },
  entry: (slug: string, signal?: AbortSignal) =>
    loadJson<EntryDetail>(`entries/${safeSegment(slug)}.json`, signal),
  country: (code: string, signal?: AbortSignal) =>
    loadJson<CountryData>(`countries/${safeSegment(code.trim().toUpperCase())}.json`, signal),
  path: (slug: string, signal?: AbortSignal) =>
    loadJson<PathData>(`paths/${safeSegment(slug)}.json`, signal),
  controls: (signal?: AbortSignal) => loadJson<CountryControl[]>("controls.json", signal),
  /** 官方动态：每日自动抓取的各国监管机构通知与来源页变化。 */
  policy: (signal?: AbortSignal) => loadJson<PolicyFeed>("policy.json", signal),
  ports: (signal?: AbortSignal) => loadJson<PortCard[]>("ports.json", signal),
  port: (slug: string, signal?: AbortSignal) =>
    loadJson<PortDetail>(`ports/${safeSegment(slug)}.json`, signal),
  providers: async (queryOrSignal?: ProviderQuery | AbortSignal, signal?: AbortSignal) => {
    const isSignal = queryOrSignal instanceof AbortSignal;
    const query = isSignal ? undefined : queryOrSignal;
    const data = await loadJson<ProviderData>("providers.json", isSignal ? queryOrSignal : signal);
    const country = (query?.country ?? "").trim().toUpperCase();
    const service = (query?.service ?? "").trim();
    return {
      ...data,
      items: data.items.filter(
        (item) =>
          (!country || item.countries.includes(country)) &&
          (!service || item.services.includes(service)),
      ),
    };
  },
  search: async (query: EntryQuery & { q: string }, signal?: AbortSignal): Promise<SearchData> => {
    const data = await index(signal);
    const tokens = tokenizeQuery(query.q);
    const rows = filterRows(data, query);
    const base = {
      facets: data.facets[query.category || ""]!,
      q: (query.q ?? "").trim(),
    };
    if (!tokens.length) {
      return { ...base, items: [], total: 0, page: query.page ?? 1, page_size: query.page_size ?? 20 };
    }
    const ranked = searchRows(rows, tokens);
    const page = paginate(ranked, query.page, query.page_size);
    const items: SearchHit[] = page.items.map((row) => ({
      entry: row.card,
      excerpt: excerpt(row, tokens),
    }));
    return { ...base, ...page, items };
  },
  sources: async (
    query: { entry_slug?: string | null; page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<Page<SourceRecordWithEntry>> => {
    const all = await loadJson<SourceRecordWithEntry[]>("sources.json", signal);
    if (query.entry_slug) {
      const data = await index(signal);
      if (!data.entries.some((row) => row.card.slug === query.entry_slug)) {
        throw notFound(`条目 ${query.entry_slug} 不存在或未公开`);
      }
    }
    const rows = query.entry_slug ? all.filter((s) => s.entry_slug === query.entry_slug) : all;
    return paginate(rows, query.page, query.page_size);
  },
  changelogs: async (
    query: { entry_slug?: string | null; page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<Page<ChangeRecord>> => {
    const all = await loadJson<ChangeRecord[]>("changelogs.json", signal);
    const rows = query.entry_slug ? all.filter((c) => c.entry_slug === query.entry_slug) : all;
    return paginate(rows, query.page, query.page_size);
  },
  stats: (signal?: AbortSignal) => loadJson<StatsData>("stats.json", signal),
  decisionAssistant: (input: DecisionAssistantRequest, signal?: AbortSignal) =>
    postAssistant<DecisionAssistantData>("/api/v1/decision-assistant", input, signal),
  /** 对话模式：一次请求返回检索步骤 + 与表单模式同构的结果 + 下一轮状态令牌。 */
  decisionAgent: (input: DecisionAgentRequest, signal?: AbortSignal) =>
    postAssistant<DecisionAgentTurn>("/api/v1/decision-agent", input, signal),
  /** 知乎热榜：全站共享数据，后端已做缓存。 */
  zhihuHot: (limit = 10, signal?: AbortSignal) =>
    getAssistant<ZhihuHotList>(`/api/v1/zhihu/hot?limit=${encodeURIComponent(String(limit))}`, signal),
  /** 知乎站内搜索：按关键词发现真实在问的问题。 */
  zhihuQuestions: (query: string, count = 5, signal?: AbortSignal) =>
    getAssistant<ZhihuSearchResult>(
      `/api/v1/zhihu/questions?q=${encodeURIComponent(query)}&count=${encodeURIComponent(String(count))}`,
      signal,
    ),
  /** 知乎问题推荐：平台按主题给出的待回答问题，需求发现的主路径。 */
  zhihuRecommend: (query: string, count = 5, signal?: AbortSignal) =>
    getAssistant<ZhihuRecommendResult>(
      `/api/v1/zhihu/recommend?q=${encodeURIComponent(query)}&count=${encodeURIComponent(String(count))}`,
      signal,
    ),
  /** 知乎开放 API 剩余额度；该查询本身不消耗业务额度。 */
  zhihuQuota: (signal?: AbortSignal) => getAssistant<ZhihuQuota>("/api/v1/zhihu/quota", signal),
  /** 某个问题下的回答摘要；翻页必须回传 next_offset。 */
  zhihuAnswers: (questionUrl: string, offset = 0, signal?: AbortSignal) =>
    getAssistant<ZhihuAnswerPage>(
      `/api/v1/zhihu/answers?question_url=${encodeURIComponent(questionUrl)}&offset=${encodeURIComponent(String(offset))}`,
      signal,
    ),
  zhihuSession: (signal?: AbortSignal) =>
    getAssistant<ZhihuSessionState>("/api/v1/auth/zhihu/me", signal),
  zhihuLogout: (signal?: AbortSignal) =>
    postAssistant<null>("/api/v1/auth/zhihu/logout", null, signal),
  /** 登录必须整页跳转：授权与回调都发生在后端域名上。 */
  zhihuLoginUrl: () => `${ASSISTANT_API_BASE}/api/v1/auth/zhihu/start`,
};
