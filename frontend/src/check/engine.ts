// 出运核查规则层：纯函数，在浏览器内运行，不上传、不保存用户输入。
// 只读站内公开数据（各国核心管控、港口页、条目），按固定规则生成结论与待办；
// 不是 AI，不做 HS 归类，不给任何有“放行”含义的结论。

import type { CountryControl, EntryDetail, PortDetail, ReviewState } from "@/api/types";

export type Stage = "inquiry" | "ordered" | "ready";
export type CertStatus = "unknown" | "none" | "applying" | "have";
export type ImportAt = "dest" | "port" | null;

export interface CheckInput {
  /** 最终进口国（ISO 两位代码）；null = 未确定 */
  to: string | null;
  from: string;
  product: string;
  stage: Stage;
  /** 空字符串 = 不知道 */
  hs: string;
  cert: CertStatus;
  /** 候选港口 slug；null = 未指定（按该国常用港口预填） */
  ports: string[] | null;
  /** 用户回答“在哪里进口”后记录，避免反复追问 */
  importAt: ImportAt;
}

export const STAGE_LABELS: Record<Stage, string> = {
  inquiry: "询价",
  ordered: "已下单",
  ready: "待装船",
};

export const CERT_LABELS: Record<CertStatus, string> = {
  unknown: "不知道",
  none: "未办理（客户说可到港后补）",
  applying: "办理中",
  have: "已取得",
};

export const DEFAULT_INPUT: CheckInput = {
  to: null,
  from: "中国",
  product: "",
  stage: "inquiry",
  hs: "",
  cert: "unknown",
  ports: null,
  importAt: null,
};

/** 首页“示例：瓷砖 → 乌干达”的条件 */
export const EXAMPLE_QUERY = {
  to: "UG",
  ports: "mombasa,dar-es-salaam",
  product: "瓷砖",
  stage: "ordered",
  cert: "none",
} as const;

// ---------- URL 读写：条件全部放进 query，刷新、分享、返回都不丢 ----------

type RawQuery = Record<string, unknown>;

function one(value: unknown): string {
  if (Array.isArray(value)) return String(value[0] ?? "");
  return value === null || value === undefined ? "" : String(value);
}

const MAX_TEXT = 60;

export function parseQuery(query: RawQuery): CheckInput {
  const to = one(query.to).trim().toUpperCase();
  const stage = one(query.stage) as Stage;
  const cert = one(query.cert) as CertStatus;
  const portsRaw = one(query.ports).trim();
  const importAt = one(query.via);
  return {
    to: /^[A-Z]{2}$/.test(to) ? to : null,
    from: one(query.from).trim().slice(0, MAX_TEXT) || DEFAULT_INPUT.from,
    product: one(query.product).trim().slice(0, MAX_TEXT),
    stage: stage in STAGE_LABELS ? stage : DEFAULT_INPUT.stage,
    hs: one(query.hs).replace(/[^\d.]/g, "").slice(0, 12),
    cert: cert in CERT_LABELS ? cert : DEFAULT_INPUT.cert,
    ports: portsRaw
      ? [...new Set(portsRaw.split(",").map((s) => s.trim()).filter((s) => /^[a-z0-9-]+$/.test(s)))]
      : null,
    importAt: importAt === "dest" || importAt === "port" ? importAt : null,
  };
}

export function toQuery(input: CheckInput): Record<string, string> {
  const query: Record<string, string> = {};
  if (input.to) query.to = input.to;
  if (input.ports && input.ports.length > 0) query.ports = input.ports.join(",");
  if (input.product) query.product = input.product;
  if (input.from && input.from !== DEFAULT_INPUT.from) query.from = input.from;
  if (input.stage !== DEFAULT_INPUT.stage) query.stage = input.stage;
  if (input.hs) query.hs = input.hs;
  if (input.cert !== DEFAULT_INPUT.cert) query.cert = input.cert;
  if (input.importAt) query.via = input.importAt;
  return query;
}

// ---------- 结果结构 ----------

export interface Evidence {
  kind: "entry" | "port";
  title: string;
  href: string;
  reviewState: ReviewState | null;
  lastVerified: string | null;
  scope: string | null;
  source: { publisher: string; title: string; url: string; quote: string } | null;
  /** 港口页条目无法逐项追溯原文时：“站内参考，待核实” */
  note: string | null;
}

export type TaskLevel = "now" | "hold" | "verify";

export interface Task {
  id: string;
  text: string;
  owner: string;
  proof: string;
  next: string;
  level: TaskLevel;
  evidence: Evidence[];
}

export interface Question {
  id: "to" | "importAt";
  text: string;
  options: { label: string; patch: Partial<CheckInput> }[];
}

export type VerdictMode = "verify-first" | "hold" | "proceed";

export interface Verdict {
  mode: VerdictMode;
  headline: string;
  now: string[];
  hold: string[];
  reasons: string[];
}

export interface PortResult {
  slug: string;
  name: string;
  country: string;
  /** 该港站内资料是否覆盖所选进口国 */
  serves: boolean;
  transit: boolean;
  tasks: Task[];
}

export interface CheckResult {
  input: CheckInput;
  destName: string | null;
  /** ports 未指定时按该国常用港口预填 */
  portsPrefilled: boolean;
  questions: Question[];
  verdict: Verdict;
  destTasks: Task[];
  commonTasks: Task[];
  ports: PortResult[];
  /** 参与对照的港口（覆盖进口国的候选港） */
  comparable: PortResult[];
  gapTasks: Task[];
}

export interface CheckData {
  controls: CountryControl[];
  /** 候选港口详情；读取失败的港口不在其中 */
  ports: PortDetail[];
  /** 已读取的条目详情（slug → 详情）；读取失败的条目缺席 */
  entries: Record<string, EntryDetail>;
  /** 全部港口简要信息，用于在未指定港口时预填 */
  portCountries: Record<string, { name: string; country: string; serves: string[] }>;
}

// ---------- 规则 ----------

function entryEvidence(slug: string, data: CheckData, fallbackTitle?: string): Evidence {
  const entry = data.entries[slug];
  if (!entry) {
    return {
      kind: "entry",
      title: fallbackTitle ?? slug,
      href: `/e/${slug}/`,
      reviewState: null,
      lastVerified: null,
      scope: null,
      source: null,
      note: "条目读取失败，请重试或打开条目核对",
    };
  }
  const source = entry.sources[0] ?? null;
  return {
    kind: "entry",
    title: entry.title,
    href: `/e/${slug}/`,
    reviewState: entry.review_state,
    lastVerified: entry.last_verified,
    scope: entry.scope,
    source: source
      ? { publisher: source.publisher, title: source.title, url: source.url, quote: source.quote }
      : null,
    note: null,
  };
}

function portEvidence(port: PortDetail): Evidence {
  return {
    kind: "port",
    title: port.name,
    href: `/port/${port.slug}/`,
    reviewState: null,
    lastVerified: port.last_verified,
    scope: null,
    source: null,
    note: "站内参考，待核实（港口页要点未逐项对应原文）",
  };
}

const ROW_RULES: Record<
  string,
  { owner: string; proof: string; next: string; text: (row: string, ctx: string) => string }
> = {
  认证: {
    owner: "认证机构 / 进口商",
    proof: "证书编号（如 CoC、LoA）或认证机构的书面豁免确认",
    next: "装船确认",
    text: (row, ctx) => `确认${ctx}是否受管，并按要求取得证书：${row}`,
  },
  单据: {
    owner: "进口商 / 清关代理",
    proof: "单据编号或代理书面确认",
    next: "到港申报",
    text: (row) => `准备目的国进口单据：${row}`,
  },
  放行: {
    owner: "清关代理",
    proof: "代理书面确认流程、时限与费用",
    next: "提货与内陆运输",
    text: (row) => `落实目的国放行环节：${row}`,
  },
  注意: {
    owner: "进口商",
    proof: "进口商书面确认已知悉并已处理",
    next: "证书与申报",
    text: (row) => `留意：${row}`,
  },
};

function isKeyEvidenceWeak(ev: Evidence): boolean {
  return ev.reviewState === null || ev.reviewState === "due" || ev.reviewState === "expired" || ev.reviewState === "draft";
}

export function runCheck(input: CheckInput, data: CheckData): CheckResult {
  const control = input.to ? data.controls.find((c) => c.code === input.to) ?? null : null;
  const destName = control?.name ?? (input.to ? input.to : null);
  const product = input.product || "本批货物";

  // 候选港：未指定时按该国常用港口预填（表单里可改），不锁定
  const portsPrefilled = input.ports === null && Boolean(control);
  const candidateSlugs = input.ports ?? control?.ports ?? [];
  const details = new Map(data.ports.map((p) => [p.slug, p]));

  const questions: Question[] = [];

  // 问题 1：最终进口国（从港口页进入时不反推）
  if (!input.to) {
    const served = new Set<string>();
    for (const slug of candidateSlugs) {
      for (const code of data.portCountries[slug]?.serves ?? []) served.add(code);
    }
    const options = data.controls
      .filter((c) => served.size === 0 || served.has(c.code))
      .map((c) => ({ label: `在${c.name}进口`, patch: { to: c.code } as Partial<CheckInput> }));
    questions.push({ id: "to", text: "这票货最终在哪个国家进口清关？", options });
  }

  // 问题 2：港口在第三国时，确认在哪里进口（只问一次）
  if (control && input.importAt === null) {
    const foreign = candidateSlugs
      .map((slug) => data.portCountries[slug])
      .filter((p): p is NonNullable<typeof p> => Boolean(p) && p!.country !== control.code && p!.serves.includes(control.code));
    const foreignCountries = [...new Set(foreign.map((p) => p.country))];
    if (foreignCountries.length > 0) {
      const names = foreignCountries.map(
        (code) => data.controls.find((c) => c.code === code)?.name ?? code,
      );
      questions.push({
        id: "importAt",
        text: `在${control.name}进口（港口只做过境），还是在港口所在国（${names.join("、")}）进口？`,
        options: [
          { label: `在${control.name}进口，经港口过境`, patch: { importAt: "dest" } },
          ...foreignCountries.map((code, index) => ({
            label: `在${names[index]}进口`,
            patch: { to: code, importAt: "dest" as const },
          })),
        ],
      });
    }
  }

  // ---------- 最终进口国要求 ----------
  const destTasks: Task[] = [];
  let certEvidence: Evidence | null = null;
  if (control) {
    for (const row of control.controls) {
      const rule = ROW_RULES[row.label];
      if (!rule) continue;
      const ev = entryEvidence(row.entry_slug, data, row.entry_title);
      if (row.label === "认证") certEvidence = ev;
      const certPending = row.label === "认证" && input.cert !== "have";
      destTasks.push({
        id: `dest-${row.label}`,
        text: rule.text(row.text, `${product}${input.hs ? `（HS ${input.hs}）` : ""}`),
        owner: rule.owner,
        proof: rule.proof,
        next: rule.next,
        level: certPending ? "hold" : row.label === "注意" ? "verify" : "now",
        evidence: [ev],
      });
    }
    const certEv = certEvidence ? [certEvidence] : [];
    if (!input.hs) {
      destTasks.unshift({
        id: "dest-hs",
        text: `确认${product}的 HS 编码，以及是否列入${control.regulator}受管清单（本页不做归类）`,
        owner: "进口商 / 报关代理",
        proof: "书面 HS 归类意见",
        next: "判断是否需证与税费",
        level: "verify",
        evidence: certEv,
      });
    }
    if (input.cert === "unknown") {
      destTasks.unshift({
        id: "dest-cert-status",
        text: "确认证书现状：未办理、办理中还是已取得",
        owner: "出口方 / 认证机构",
        proof: "申请编号或证书编号",
        next: "装船确认",
        level: "verify",
        evidence: certEv,
      });
    }
    if (input.cert === "none") {
      destTasks.unshift({
        id: "dest-cert-later",
        text: `“证书可到港后补”须由进口商书面说明依据，并向认证机构核实${control.name}是否允许`,
        owner: "进口商 / 认证机构",
        proof: "认证机构书面答复",
        next: "装船确认",
        level: "hold",
        evidence: certEv,
      });
    }
  }

  // ---------- 两港各自的过境与交接条件 ----------
  const portResults: PortResult[] = candidateSlugs.map((slug) => {
    const detail = details.get(slug);
    const brief = data.portCountries[slug];
    const country = detail?.country ?? brief?.country ?? "";
    const serves = Boolean(control) && Boolean((detail?.serves ?? brief?.serves ?? []).includes(control!.code));
    return {
      slug,
      name: detail?.name ?? brief?.name ?? slug,
      country,
      serves,
      transit: Boolean(control) && country !== control!.code,
      tasks: [],
    };
  });

  const comparable = portResults.filter((p) => p.serves && details.has(p.slug));
  const itemsByPort = new Map<string, { title: string; detail: string | null }[]>();
  for (const port of comparable) {
    const detail = details.get(port.slug)!;
    let section = port.transit
      ? detail.sections.find((s) => control && s.title.includes(control.name))
      : detail.sections.find((s) => s.kind === "steps");
    if (!section && !port.transit) section = detail.sections[0];
    itemsByPort.set(port.slug, section?.items ?? []);
  }
  // 共用事项：所有参与对照的港口都列出的同名事项，只列一次
  const commonTitles =
    comparable.length > 1
      ? [...(itemsByPort.get(comparable[0]!.slug) ?? [])]
          .map((item) => item.title)
          .filter((title) => comparable.every((p) => itemsByPort.get(p.slug)?.some((i) => i.title === title)))
      : [];
  const commonTasks: Task[] = commonTitles.map((title, index) => {
    const item = itemsByPort.get(comparable[0]!.slug)!.find((i) => i.title === title)!;
    return {
      id: `common-${index}`,
      text: item.detail ? `${title}：${item.detail}` : title,
      owner: "清关代理",
      proof: "代理书面确认两港均按此办理",
      next: "选港与订舱",
      level: "verify",
      evidence: comparable.map((p) => portEvidence(details.get(p.slug)!)),
    };
  });
  for (const port of comparable) {
    const detail = details.get(port.slug)!;
    const items = (itemsByPort.get(port.slug) ?? []).filter((i) => !commonTitles.includes(i.title));
    port.tasks = items.map((item, index) => ({
      id: `${port.slug}-${index}`,
      text: item.detail ? `${item.title}：${item.detail}` : item.title,
      owner: port.transit ? "清关代理 / 承运人" : "清关代理",
      proof: "代理书面确认",
      next: port.transit ? "过境与交接" : "到港申报",
      level: "verify" as const,
      evidence: [portEvidence(detail)],
    }));
    if (port.transit && items.length === 0 && commonTitles.length === 0) {
      port.tasks.push({
        id: `${port.slug}-no-transit`,
        text: `站内没有${port.name}到${control!.name}的过境资料，请向代理核实过境手续`,
        owner: "清关代理 / 承运人",
        proof: "代理书面说明",
        next: "选港",
        level: "verify",
        evidence: [portEvidence(detail)],
      });
    }
    port.tasks.push({
      id: `${port.slug}-agent`,
      text: `确定${port.name}的清关代理与交接安排${port.transit ? `（货物在此过境去${control!.name}）` : ""}`,
      owner: "进口商 / 清关代理",
      proof: "代理委托与交接清单",
      next: "订舱",
      level: "now",
      evidence: [portEvidence(detail)],
    });
  }

  // ---------- 暂缺：价格、船期、陆运（站内没有经营数据） ----------
  const gapTasks: Task[] = comparable.map((port) => ({
    id: `gap-${port.slug}`,
    text: `经${port.name}：海运报价、船期${port.transit ? `、到${control!.name}的陆运与时效` : "、港口到收货地的陆运"}`,
    owner: "货代 / 承运人",
    proof: "书面报价（币种、箱型、有效期、包含项）与船期表",
    next: "选港与订舱",
    level: "now",
    evidence: [],
  }));

  // ---------- 结论 ----------
  const reasons: string[] = [];
  const now: string[] = [];
  const hold: string[] = [];
  let mode: VerdictMode;

  const missingPorts = candidateSlugs.filter((slug) => !details.has(slug));
  if (!input.to) {
    mode = "verify-first";
    reasons.push("未确定最终进口国，无法判断适用哪国的准入规则；港口所在国的规则不能直接套用到过境货上。");
    now.push("先确认最终进口国（见上方问题）");
  } else if (!control) {
    mode = "verify-first";
    reasons.push(`站内没有${input.to}的核心管控数据。数据缺失不等于该国没有要求。`);
    now.push("向进口商与当地代理核实目的国准入要求");
  } else {
    const preShipment = /装运前|进口前/.test(control.mode);
    const certRow = control.controls.find((r) => r.label === "认证");
    if (!certEvidence || isKeyEvidenceWeak(certEvidence)) {
      mode = "verify-first";
      reasons.push(
        certEvidence?.reviewState === "expired"
          ? "关键认证依据已失效，不能作为装船依据。"
          : certEvidence?.reviewState === "due"
            ? "关键认证依据处于待复核状态，不能单独作为装船依据。"
            : "关键认证依据读取失败，暂时无法判断。",
      );
    } else if (input.cert === "have") {
      mode = "proceed";
    } else {
      mode = "hold";
    }

    if (certRow) {
      reasons.push(`${control.name}：${control.regulator}，${control.mode}；${certRow.text}。`);
    }
    if (input.cert === "none" && preShipment) {
      reasons.push(`客户所说“证书可到港后补”，与站内记录的“${control.mode}”不一致，须认证机构书面确认。`);
    } else if (input.cert === "none") {
      reasons.push("证书尚未办理，到港后按目的国规定处理，可能需检测或延误放行。");
    } else if (input.cert === "applying") {
      reasons.push("证书仍在办理中，取得前不宜确认装船。");
    } else if (input.cert === "unknown") {
      reasons.push("证书状态未知。");
    }
    if (!input.hs) reasons.push("未提供 HS 编码，是否受管待确认；本页不替你归类。");
    if (comparable.length === 0) {
      reasons.push(`所选候选港在站内都没有到${control.name}的资料，请改选港口或向代理核实。`);
    }
    if (missingPorts.length > 0) {
      reasons.push(`有 ${missingPorts.length} 个港口资料读取失败，可重试。`);
    }
    if (input.stage === "ready" && mode !== "proceed") {
      reasons.push("已到待装船阶段：证书问题会直接影响订舱和开船。");
    }

    now.push(
      input.cert === "have"
        ? "核对证书编号、产品与数量与本批货物一致"
        : `联系认证机构，确认${product}是否受管及办理路线`,
    );
    now.push("备齐形式发票、装箱单与产品资料");
    if (comparable.length > 1) now.push(`向货代分别询${comparable.map((p) => p.name).join("与")}的报价与船期`);
    else if (comparable.length === 1) now.push(`向货代询${comparable[0]!.name}的报价与船期`);
    if (input.stage === "inquiry") now.push("在报价或合同里写明证书由谁办、费用谁出");

    if (mode === "proceed") {
      hold.push("装船前仍需进口商或认证机构书面确认证书覆盖本批货物");
    } else {
      hold.push("向客户确认装船");
      if (mode === "hold") hold.push("订舱（取得证书或书面确认前）");
    }
  }

  const headline =
    mode === "verify-first"
      ? "先核实，暂不确认"
      : mode === "hold"
        ? "可以推进准备工作，暂缓确认装船"
        : "可推进到装船前核对（不等于已放行）";

  return {
    input,
    destName,
    portsPrefilled,
    questions,
    verdict: { mode, headline, now, hold, reasons },
    destTasks,
    commonTasks,
    ports: portResults,
    comparable,
    gapTasks,
  };
}

// ---------- 纯文本清单（可复制） ----------

export function checklistText(result: CheckResult, origin: string): string {
  const lines: string[] = [];
  const { input } = result;
  lines.push(
    `出运核查清单（规则核查，非 AI；以原文为准）`,
    `条件：${input.from} → ${result.destName ?? "进口国未定"}｜产品：${input.product || "未填"}｜HS：${input.hs || "不知道"}｜阶段：${STAGE_LABELS[input.stage]}｜证书：${CERT_LABELS[input.cert]}`,
    `结论：${result.verdict.headline}`,
    "",
    "事项｜谁来确认｜完成凭据｜影响的下一步｜依据",
  );
  const section = (title: string, tasks: Task[]) => {
    if (tasks.length === 0) return;
    lines.push(`【${title}】`);
    for (const task of tasks) {
      const refs = task.evidence.map((ev) => `${origin}${ev.href}`).join(" ");
      lines.push(`- ${task.text}｜${task.owner}｜${task.proof}｜${task.next}｜${refs || "待问"}`);
    }
  };
  section(`最终进口国要求（${result.destName ?? "未定"}）`, result.destTasks);
  section("两港共用", result.commonTasks);
  for (const port of result.comparable) section(port.name, port.tasks);
  section("暂缺：价格、船期与陆运", result.gapTasks);
  return lines.join("\n");
}
