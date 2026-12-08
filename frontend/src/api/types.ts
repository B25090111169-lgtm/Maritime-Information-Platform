// 与 /api/v1 的 OpenAPI 契约对齐；字段均为 snake_case，不在前端另造命名。

export type ReviewState = "current" | "due" | "expired" | "draft";
export type EntryStatus = "draft" | "published" | "expired";
export type CostKind = "free" | "paid" | "unknown";
export type ChangeType = "created" | "updated" | "verified" | "expired";
export type UpdatedWindow = "30" | "90" | "all";

export interface CategoryRef {
  id: string;
  slug: string;
  name: string;
}

export interface Category extends CategoryRef {
  parent_id: string | null;
  order: number;
}

export interface Country {
  code: string;
  name: string;
}

export interface PathSummary {
  slug: string;
  title: string;
  summary: string;
}

export interface EntryCard {
  slug: string;
  title: string;
  category: CategoryRef;
  countries: string[];
  industries: string[];
  audience: string[];
  summary: string;
  cost: string | null;
  cost_kind: CostKind;
  duration: string | null;
  last_verified: string;
  review_due_date: string;
  status: EntryStatus;
  review_state: ReviewState;
}

export interface EntryStep {
  order: number;
  title: string;
  detail: string;
}

export interface SourceRecord {
  id: number;
  entry_slug: string;
  publisher: string;
  title: string;
  url: string;
  published_at: string | null;
  quote: string;
}

export interface SourceRecordWithEntry extends SourceRecord {
  entry_title: string;
}

export interface EntryDetail extends EntryCard {
  scope: string;
  body_md: string;
  steps: EntryStep[];
  pitfalls: string[];
  effective_from: string | null;
  review_cycle_days: number;
  sources: SourceRecord[];
  related_entries: EntryCard[];
}

export interface ChangeRecord {
  id: number;
  entry_slug: string;
  entry_title: string;
  date: string;
  change_type: ChangeType;
  before: string | null;
  after: string;
  editor: string;
}

export interface Facets {
  countries: string[];
  industries: string[];
  audiences: string[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface EntryListData extends Page<EntryCard> {
  facets: Facets;
}

export interface ExcerptSegment {
  text: string;
  matched: boolean;
}

export interface SearchHit {
  entry: EntryCard;
  excerpt: ExcerptSegment[];
}

export interface SearchData extends Page<SearchHit> {
  facets: Facets;
  q: string;
}

export interface CountrySection {
  key: "access" | "tax" | "logistics" | "payment";
  title: string;
  entries: EntryCard[];
}

export interface CountryData {
  code: string;
  name: string;
  sections: CountrySection[];
}

export interface PathStepData {
  order: number;
  note: string;
  entry: EntryCard;
}

export interface PathData {
  slug: string;
  title: string;
  summary: string;
  steps: PathStepData[];
}

export interface Provider {
  id: string;
  name: string;
  type: string;
  countries: string[];
  services: string[];
  pricing_model: string;
  website: string;
  verified_at: string;
  is_sponsor: boolean;
}

export interface ProviderData {
  items: Provider[];
  facets: { countries: string[]; services: string[] };
}

export interface HomeData {
  categories: Category[];
  featured_paths: PathSummary[];
  recent_changes: ChangeRecord[];
  latest_entries: EntryCard[];
}

export interface CatalogData {
  categories: Category[];
  countries: Country[];
  paths: PathSummary[];
}

export interface StatsData {
  public_entry_count: number;
  source_count: number;
  changelog_count: number;
}

export interface SubmissionCreated {
  id: string;
  status: "pending" | "accepted" | "rejected";
  created_at: string;
}

export interface SubmissionInput {
  type: "correction" | "entry";
  entry_slug?: string | null;
  description: string;
  suggestion?: string | null;
  source_url?: string | null;
  contact?: string | null;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  fields: Record<string, string>;
}

/** 首页 / 国别页的“各国核心管控”卡：每行都指向一个已公开条目。 */
export interface ControlRow {
  label: "认证" | "单据" | "放行" | "注意";
  text: string;
  entry_slug: string;
  entry_title: string;
}

export interface CountryControl {
  code: string;
  name: string;
  regulator: string;
  mode: string;
  /** 近期有政策变化、需要特别留意的国家（卡片加 ember 角光） */
  attention: boolean;
  controls: ControlRow[];
  ports: string[];
  entry_count: number;
  last_verified: string | null;
}

export interface PortCard {
  slug: string;
  name: string;
  name_en: string;
  country: string;
  role: string;
  summary: string;
  serves: string[];
  last_verified: string;
}

export interface PortSection {
  title: string;
  kind: "list" | "steps";
  items: { title: string; detail: string | null }[];
}

export interface PortDetail extends PortCard {
  authorities: { name: string; duty: string }[];
  sections: PortSection[];
  notes: string[];
  related_entries: EntryCard[];
  sources: SourceRecord[];
}

/** 官方动态（policy_watch/feed.json，由每日定时任务自动抓取，未经人工核实）。 */
export type PolicyFetchStatus = "ok" | "failed";

export interface PolicySource {
  id: string;
  country: string;
  agency: string;
  name: string;
  url: string;
  homepage: string | null;
  kind: "rss" | "html";
  status: PolicyFetchStatus;
  httpStatus: number | null;
  error: string;
  lastAttemptAt: string;
  lastSuccessAt: string | null;
  itemCount: number;
}

export interface PolicyItem {
  id: string;
  sourceId: string;
  country: string;
  agency: string;
  title: string;
  url: string;
  publishedAt: string | null;
  firstSeen: string;
  lastSeen: string;
  /** 建立监测时页面上已有的通知；不是新发现。 */
  baseline: boolean;
  /** 标题命中进口合规关键词（SONCAP、PVoC、关税、建材等），只是提示。 */
  relevant?: boolean;
}

export interface PolicyPage {
  url: string;
  title: string;
  publisher: string;
  countries: string[];
  entries: string[];
  status: PolicyFetchStatus;
  httpStatus: number | null;
  error: string;
  kind: "html" | "pdf" | "file" | null;
  lastAttemptAt: string;
  lastSuccessAt: string | null;
  firstCheckedAt: string | null;
  lastChangedAt: string | null;
}

export interface PolicyFeed {
  generatedAt: string | null;
  baselineAt: string | null;
  note: string;
  sources: PolicySource[];
  items: PolicyItem[];
  pages: PolicyPage[];
}

// 决策助手契约（与 backend/app/schemas/decision_assistant.py 严格对齐）
export type DecisionMode = "single" | "compare" | "checklist";
export type DecisionStatus =
  | "answered"
  | "needs_clarification"
  | "retrieval_only"
  | "insufficient_evidence";
export type DegradedReason =
  | "missing_api_key"
  | "llm_timeout"
  | "llm_upstream_error"
  | "invalid_model_output"
  | "citation_validation_failed";
export type ConditionSource = "user" | "rule";
export type PublicReviewState = "current" | "due" | "expired";
export type ChecklistRequirementType =
  | "official_required"
  | "conditional"
  | "recommended_verify";
export type ComparisonCellStatus =
  | "supported"
  | "insufficient_data"
  | "unverified_source"
  | "due_review";
export type ComparisonDimension =
  | "适用范围"
  | "装运前事项"
  | "单证"
  | "费用/周期"
  | "待核实项";

export interface DecisionConditionsInput {
  destination_country?: string | null;
  compare_countries?: string[];
  transit_port?: string | null;
  origin_country?: string | null;
  product?: string | null;
  shipment_stage?: string | null;
  hs_code?: string | null;
  certificate_status?: string | null;
}

export interface DecisionAssistantRequest {
  mode: DecisionMode;
  question: string;
  conditions?: DecisionConditionsInput;
}

/** 对话模式：v1 不支持双国比较（需要成对候选，留待 compare 模式稳定后再加）。 */
export type AgentMode = "single" | "checklist";
export type AgentTurnStatus = "answered" | "needs_input" | "insufficient_evidence" | "refused";

export interface DecisionAgentRequest {
  message: string;
  /** 上一轮返回的签名状态令牌；首轮为空。 */
  state?: string | null;
  mode?: AgentMode;
  conditions?: DecisionConditionsInput;
}

export interface AgentStep {
  index: number;
  tool: string;
  added: number;
  total: number;
  note: string | null;
}

export interface KnownConditionItem {
  key: string;
  label: string;
  value: string;
  source: ConditionSource;
}

export interface ApplicabilityScope {
  summary: string;
  countries: Country[];
  transit_notes: string[];
  review_warnings: string[];
  source_limitations: string[];
  boundaries: string[];
}

export interface DecisionCitation {
  entry_slug: string;
  entry_title: string;
  country_code: string;
  source_id: number;
  publisher: string;
  title: string;
  quote: string;
  url: string;
  published_at: string | null;
  last_verified: string;
  effective_from: string | null;
  review_state: PublicReviewState;
  unverified_source_note: string | null;
}

export interface DecisionFact {
  statement: string;
  country_code: string;
  review_warning: string | null;
  citations: DecisionCitation[];
}

export interface OpenQuestion {
  key: string;
  question: string;
  why_it_matters: string;
}

export interface ChecklistItem {
  order: number;
  action: string;
  owner: string;
  evidence_needed: string;
  blocks_next_step: string;
  requirement_type: ChecklistRequirementType;
  country_code: string;
  citations: DecisionCitation[];
}

export interface ComparisonCell {
  country_code: string;
  country_name: string;
  summary: string;
  status: ComparisonCellStatus;
  citations: DecisionCitation[];
}

export interface ComparisonRow {
  dimension: ComparisonDimension;
  cells: ComparisonCell[];
}

export interface DecisionMeta {
  request_id: string;
  candidate_count: number;
  llm_used: boolean;
  disclaimer: string;
}

export interface DecisionAssistantData {
  mode: DecisionMode;
  status: DecisionStatus;
  degraded_reason: DegradedReason | null;
  headline_recommendation: string;
  known_conditions: KnownConditionItem[];
  applicability_scope: ApplicabilityScope;
  facts: DecisionFact[];
  open_questions: OpenQuestion[];
  checklist: ChecklistItem[];
  comparison_rows: ComparisonRow[];
  meta: DecisionMeta;
}

// ---------------------------------------------------------------- 知乎（社区信号，非官方来源）
// is_official 恒为 false：知乎是用户生成内容，只用于发现需求与话题，
// 不能作为合规依据，也不会出现在任何 DecisionCitation 里。

export interface ZhihuHotItem {
  title: string;
  url: string;
  summary: string;
  thumbnail_url: string | null;
  is_official: boolean;
}

export interface ZhihuHotList {
  items: ZhihuHotItem[];
  source: string;
  is_official_source: boolean;
  cached: boolean;
  /** 每日额度耗尽时返回的过期缓存，仍可阅读但可能不是最新。 */
  stale: boolean;
}

export interface ZhihuSearchItem {
  title: string;
  url: string;
  content_type: string | null;
  excerpt: string;
  author_name: string | null;
  vote_up_count: number | null;
  comment_count: number | null;
  is_official: boolean;
}

export interface ZhihuSearchResult {
  query: string;
  items: ZhihuSearchItem[];
  source: string;
  is_official_source: boolean;
  cached: boolean;
  stale: boolean;
}

/** 问题推荐：平台按主题给出的「值得回答的问题」，与站内搜索是不同接口。 */
export interface ZhihuRecommendItem {
  title: string;
  url: string;
  is_official: boolean;
}

export interface ZhihuRecommendResult {
  query: string;
  items: ZhihuRecommendItem[];
  source: string;
  is_official_source: boolean;
  cached: boolean;
  stale: boolean;
}

export interface ZhihuQuotaGroup {
  api_id: string | null;
  name: string | null;
  total: number | null;
  used: number | null;
  remaining: number | null;
}

export interface ZhihuQuota {
  groups: ZhihuQuotaGroup[];
  cached: boolean;
}

export interface ZhihuAnswerItem {
  summary: string;
  url: string | null;
  content_type: string | null;
  content_token: string | null;
  is_official: boolean;
}

export interface ZhihuAnswerPage {
  items: ZhihuAnswerItem[];
  /** 翻页只能用这个值；按返回条数自算偏移会跳过被过滤的回答。 */
  next_offset: number | null;
  is_end: boolean;
  source: string;
  is_official_source: boolean;
}

export interface ZhihuSessionUser {
  /** 字符串：知乎 uid 是 int64，数字形式会在 JSON.parse 丢精度。 */
  uid: string;
  name: string;
  avatar_url: string | null;
  expires_at: number;
}

export interface ZhihuSessionState {
  authenticated: boolean;
  login_available: boolean;
  user: ZhihuSessionUser | null;
}

export interface DecisionAgentTurn {
  status: AgentTurnStatus;
  /** 下一轮要原样回传的签名状态令牌。 */
  state: string | null;
  steps: AgentStep[];
  /** 与表单模式完全相同的结果结构，因此结果区组件可直接复用。 */
  data: DecisionAssistantData;
}
