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
