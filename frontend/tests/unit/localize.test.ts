import { describe, expect, it } from "vitest";
import {
  COUNTRIES,
  DEFAULT_LOCALIZE,
  EXAMPLE_SOURCE,
  buildDraft,
  checkSource,
  checkTone,
  complianceLine,
  languagesFor,
  type LocalizeInput,
} from "@/tools/localize";
import { COUNTRY_EN } from "@/data/countries";

const base = (over: Partial<LocalizeInput> = {}): LocalizeInput => ({ ...DEFAULT_LOCALIZE, ...over });

describe("localize", () => {
  it("covers every site country with tips", () => {
    expect(COUNTRIES.map((c) => c.code).sort()).toEqual(Object.keys(COUNTRY_EN).sort());
    for (const c of COUNTRIES) expect(c.tips.length).toBeGreaterThan(0);
  });

  it("defaults lusophone countries to Portuguese", () => {
    expect(languagesFor("AO")[0]).toBe("pt");
    expect(languagesFor("NG")[0]).toBe("en");
    expect(languagesFor("GW")).toContain("fr");
  });

  it("names the regulator only where the site has sources", () => {
    expect(complianceLine("NG", "en")).toContain("SONCAP");
    expect(complianceLine("MZ", "pt")).toContain("INNOQ CAP");
    expect(complianceLine("ST", "pt")).not.toMatch(/CoC|CAP/);
  });

  it("builds a product page with chosen points and specs kept verbatim", () => {
    const d = buildDraft(base({ specs: "600 × 600 mm\n800 × 800 mm", points: ["waterproof"], company: "Acme" }));
    expect(d.title).toBe("Ceramic tiles – Acme");
    expect(d.body).toContain("- 600 × 600 mm");
    expect(d.body).toContain("Water- and moisture-resistant");
    expect(d.body).toContain("Lagos (Apapa)");
  });

  it("writes Portuguese social and French WhatsApp copy", () => {
    const social = buildDraft(base({ country: "AO", lang: "pt", format: "social" }));
    expect(social.body).toContain("Luanda");
    expect(social.body).toContain("#Angola");
    const wa = buildDraft(base({ country: "GW", lang: "fr", format: "whatsapp" }));
    expect(wa.body.startsWith("Bonjour")).toBe(true);
  });

  it("flags risky Chinese claims in the example", () => {
    const phrases = checkSource(EXAMPLE_SOURCE).map((f) => f.phrase);
    expect(phrases).toEqual(expect.arrayContaining(["全球第一", "价格最低", "百分百", "包清关"]));
    expect(checkSource("规格 600×600 mm，耐磨防滑")).toEqual([]);
  });

  it("checks tone per language and leftover placeholders", () => {
    expect(checkTone("Our cheap tiles", "en")[0]?.phrase).toBe("cheap");
    expect(checkTone("Our cheap tiles", "pt")).toEqual([]);
    expect(checkTone("Preço barato", "pt")[0]?.suggest).toBe("competitivo");
    expect(checkTone("Contact [your company]", "en").some((f) => f.why.includes("占位"))).toBe(true);
  });
});
