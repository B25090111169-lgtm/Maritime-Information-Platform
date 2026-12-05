import { describe, expect, it } from "vitest";
import type { CountryControl, EntryDetail, PortDetail, ReviewState } from "@/api/types";
import { checklistText, parseQuery, runCheck, toQuery, type CheckData } from "@/check/engine";
import { compareQuotes, emptyQuote } from "@/check/quotes";

function control(code: string, name: string, ports: string[], mode = "装运前认证"): CountryControl {
  return {
    code,
    name,
    regulator: `${code}BS · PVoC`,
    mode,
    attention: false,
    ports,
    entry_count: 1,
    last_verified: "2026-11-28",
    controls: [
      { label: "认证", text: "装运前取得 CoC", entry_slug: `${code.toLowerCase()}-pvoc`, entry_title: `${name} PVoC` },
      { label: "单据", text: "进口申报", entry_slug: `${code.toLowerCase()}-pvoc`, entry_title: `${name} PVoC` },
    ],
  };
}

function entry(slug: string, country: string, state: ReviewState = "current"): EntryDetail {
  return {
    slug,
    title: `${slug} 标题`,
    category: { id: "c", slug: "product-certification", name: "产品认证" },
    countries: [country],
    industries: [],
    audience: [],
    summary: "",
    cost: null,
    cost_kind: "unknown",
    duration: null,
    last_verified: "2026-11-28",
    review_due_date: "2027-01-01",
    status: state === "expired" ? "expired" : "published",
    review_state: state,
    scope: `${country} 适用范围`,
    body_md: "",
    steps: [],
    pitfalls: [],
    effective_from: null,
    review_cycle_days: 30,
    sources: [{ id: 1, entry_slug: slug, publisher: "官方", title: "原文", url: "https://example.gov/x", published_at: null, quote: "quote" }],
    related_entries: [],
  };
}

function port(slug: string, name: string, country: string, serves: string[], transitTo?: string): PortDetail {
  return {
    slug,
    name,
    name_en: name,
    country,
    role: "",
    summary: "",
    serves,
    last_verified: "2026-12-05",
    authorities: [],
    sections: [
      { title: "到港办理顺序", kind: "steps", items: [{ title: `${name}申报`, detail: null }] },
      ...(transitTo
        ? [
            {
              title: `转运${transitTo}`,
              kind: "list" as const,
              items: [
                { title: "单一关税区（SCT）", detail: "只申报一次" },
                { title: `${name}独有事项`, detail: null },
              ],
            },
          ]
        : []),
    ],
    notes: [],
    related_entries: [],
    sources: [],
  };
}

const controls = [
  control("UG", "乌干达", ["mombasa", "dar-es-salaam"]),
  control("KE", "肯尼亚", ["mombasa"]),
  control("TZ", "坦桑尼亚", ["dar-es-salaam"]),
  control("ZA", "南非", ["durban"], "进口前取得批准"),
];
const allPorts = {
  mombasa: port("mombasa", "蒙巴萨港", "KE", ["KE", "UG"], "乌干达"),
  "dar-es-salaam": port("dar-es-salaam", "达累斯萨拉姆港", "TZ", ["TZ", "UG"], "乌干达"),
  durban: port("durban", "德班港", "ZA", ["ZA"]),
};
const portCountries = Object.fromEntries(
  Object.values(allPorts).map((p) => [p.slug, { name: p.name, country: p.country, serves: p.serves }]),
);

function data(slugs: string[], entries: Record<string, EntryDetail>): CheckData {
  return { controls, ports: slugs.map((s) => allPorts[s as keyof typeof allPorts]), entries, portCountries };
}

describe("出运核查规则层", () => {
  it("URL 条件可往返，非法值回落为默认", () => {
    const input = parseQuery({ to: "ug", ports: "mombasa,dar-es-salaam,<x>", product: "瓷砖", cert: "bogus", stage: "ready" });
    expect(input.to).toBe("UG");
    expect(input.ports).toEqual(["mombasa", "dar-es-salaam"]);
    expect(input.cert).toBe("unknown");
    expect(parseQuery(toQuery(input))).toEqual(input);
  });

  it("瓷砖 → 乌干达、证书未办：两港共用只列一次，暂缓确认装船，不给放行结论", () => {
    const input = parseQuery({ to: "UG", ports: "mombasa,dar-es-salaam", product: "瓷砖", cert: "none", via: "dest" });
    const result = runCheck(input, data(["mombasa", "dar-es-salaam"], { "ug-pvoc": entry("ug-pvoc", "UG") }));
    expect(result.verdict.mode).toBe("hold");
    expect(result.verdict.hold).toContain("向客户确认装船");
    expect(result.comparable.map((p) => p.slug)).toEqual(["mombasa", "dar-es-salaam"]);
    expect(result.commonTasks.map((t) => t.text)).toEqual(["单一关税区（SCT）：只申报一次"]);
    for (const p of result.comparable) {
      expect(p.tasks.some((t) => t.text.includes("单一关税区"))).toBe(false);
      expect(p.transit).toBe(true);
    }
    expect(result.destTasks.some((t) => t.text.includes("HS 编码"))).toBe(true);
    expect(result.destTasks.find((t) => t.id === "dest-认证")?.evidence[0]?.source?.url).toBe("https://example.gov/x");
    expect(result.gapTasks).toHaveLength(2);
    expect(JSON.stringify(result.verdict)).not.toMatch(/可以装船|已放行|可放行/);
  });

  it("从港口进入、未填进口国：先追问，不反推进口国", () => {
    const result = runCheck(parseQuery({ ports: "mombasa" }), data(["mombasa"], {}));
    expect(result.questions[0]?.id).toBe("to");
    expect(result.questions[0]?.options.map((o) => o.patch.to)).toEqual(["UG", "KE"]);
    expect(result.verdict.mode).toBe("verify-first");
    expect(result.destTasks).toHaveLength(0);
  });

  it("港口在第三国时问一次在哪里进口；回答后不再问", () => {
    const q = runCheck(parseQuery({ to: "UG", ports: "mombasa" }), data(["mombasa"], { "ug-pvoc": entry("ug-pvoc", "UG") }));
    expect(q.questions.map((x) => x.id)).toEqual(["importAt"]);
    const a = runCheck(parseQuery({ to: "UG", ports: "mombasa", via: "dest" }), data(["mombasa"], { "ug-pvoc": entry("ug-pvoc", "UG") }));
    expect(a.questions).toHaveLength(0);
  });

  it("改成肯尼亚后重新计算，乌干达的结论和引用不残留", () => {
    const result = runCheck(
      parseQuery({ to: "KE", ports: "mombasa,dar-es-salaam" }),
      data(["mombasa", "dar-es-salaam"], { "ke-pvoc": entry("ke-pvoc", "KE") }),
    );
    const text = JSON.stringify(result);
    expect(text).not.toContain("乌干达");
    expect(text).not.toContain("ug-pvoc");
    expect(result.comparable.map((p) => p.slug)).toEqual(["mombasa"]);
    expect(result.ports.find((p) => p.slug === "dar-es-salaam")?.serves).toBe(false);
  });

  it("南非 + 德班：单港结果，不硬凑双港", () => {
    const result = runCheck(parseQuery({ to: "ZA" }), data(["durban"], { "za-pvoc": entry("za-pvoc", "ZA") }));
    expect(result.portsPrefilled).toBe(true);
    expect(result.comparable).toHaveLength(1);
    expect(result.commonTasks).toHaveLength(0);
  });

  it("关键依据待复核、已失效或读取失败：只给“先核实，暂不确认”", () => {
    const cases: Record<string, EntryDetail>[] = [{ "ug-pvoc": entry("ug-pvoc", "UG", "due") }, { "ug-pvoc": entry("ug-pvoc", "UG", "expired") }, {}];
    for (const entries of cases) {
      const r = runCheck(parseQuery({ to: "UG", ports: "mombasa", cert: "have", via: "dest" }), data(["mombasa"], entries));
      expect(r.verdict.mode).toBe("verify-first");
      expect(r.verdict.headline).toBe("先核实，暂不确认");
    }
  });

  it("站内没有该国数据：不当作没有要求", () => {
    const r = runCheck(parseQuery({ to: "ET" }), data([], {}));
    expect(r.verdict.mode).toBe("verify-first");
    expect(r.verdict.reasons.join("")).toContain("不等于该国没有要求");
  });

  it("纯文本清单含表头与依据链接", () => {
    const r = runCheck(parseQuery({ to: "UG", ports: "mombasa,dar-es-salaam", via: "dest" }), data(["mombasa", "dar-es-salaam"], { "ug-pvoc": entry("ug-pvoc", "UG") }));
    const text = checklistText(r, "https://site");
    expect(text).toContain("事项｜谁来确认｜完成凭据｜影响的下一步｜依据");
    expect(text).toContain("https://site/e/ug-pvoc/");
    expect(text).toContain("【两港共用】");
  });
});

describe("报价比较", () => {
  const base = (port: string, extra: Partial<ReturnType<typeof emptyQuote>> = {}) => ({
    ...emptyQuote(port, port),
    amount: "3000",
    origin: "广州",
    destination: "坎帕拉",
    includes: "海运+陆运",
    validUntil: "2026-12-31",
    days: "40",
    ...extra,
  });

  it("同口径才给出更便宜 / 更快", () => {
    const r = compareQuotes([base("A"), base("B", { amount: "2800", days: "45" })], "2026-12-05");
    expect(r.cheapest).toBe("B");
    expect(r.fastest).toBe("A");
  });

  it("币种不同、过期或缺时效时不比较", () => {
    const r = compareQuotes(
      [base("A", { currency: "CNY" }), base("B", { validUntil: "2026-11-01", days: "" })],
      "2026-12-05",
    );
    expect(r.cheapest).toBeNull();
    expect(r.fastest).toBeNull();
    expect(r.reasons.join("|")).toMatch(/币种不同.*B报价已过期.*未录入全程时效/);
  });
});
