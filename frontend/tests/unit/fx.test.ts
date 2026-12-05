import { describe, expect, it } from "vitest";
import { BANK_RATE_LINKS, bestChannel, channelFromBank, cnyPerHkd, emptyChannel, evaluate, type FxChannel } from "@/tools/fx";

function ch(name: string, extra: Partial<FxChannel>): FxChannel {
  return { ...emptyChannel(name, name), arrival: "实时", validUntil: "2026-12-31", fee: "0", ...extra };
}
const NOW = "2026-12-05";

describe("换汇比较", () => {
  it("牌价更好但手续费更高的一家，净到账更少排在后面", () => {
    const rows = evaluate(
      [ch("好牌价", { rate: "0.9100", fee: "200" }), ch("差牌价", { rate: "0.9150", fee: "0" })],
      "budget",
      10000,
      NOW,
    );
    expect(rows.map((r) => r.channel.name)).toEqual(["差牌价", "好牌价"]);
    expect(rows[0]!.value).toBeCloseTo(10000 / 0.915, 2);
    expect(rows[1]!.value).toBeCloseTo(9800 / 0.91, 2);
    expect(bestChannel(rows)?.channel.name).toBe("差牌价");
  });

  it("报价单位统一：每 100 HKD 牌价与反向报价换算正确", () => {
    expect(cnyPerHkd("91.50", "cny_per_100hkd")).toBeCloseTo(0.915);
    expect(cnyPerHkd("1.0929", "hkd_per_cny")).toBeCloseTo(0.915, 3);
    // 把反向报价当成正向：明显偏离常见区间，给出提示
    const [row] = evaluate([ch("读反", { rate: "1.0929" })], "budget", 10000, NOW);
    expect(row!.warning).not.toBeNull();
  });

  it("固定到账按总付款从低到高；从到账扣费换算正确", () => {
    const rows = evaluate(
      [ch("A", { rate: "0.92", fee: "50", feeMode: "arrival" }), ch("B", { rate: "0.91", fee: "100" })],
      "receive",
      10000,
      NOW,
    );
    // A：(10000 + 50) × 0.92 = 9246；B：10000 × 0.91 + 100 = 9200 → B 付得更少
    expect(rows.map((r) => r.channel.name)).toEqual(["B", "A"]);
    expect(rows[0]!.value).toBeCloseTo(9200, 2);
    expect(rows[1]!.value).toBeCloseTo(9246, 2);
  });

  it("缺费、过期或优惠资格未确认时不得给出“最划算”", () => {
    expect(bestChannel(evaluate([ch("A", { rate: "0.91", fee: "" }), ch("B", { rate: "0.92" })], "budget", 10000, NOW))).toBeNull();
    expect(bestChannel(evaluate([ch("A", { rate: "0.91", validUntil: "2026-12-01" }), ch("B", { rate: "0.92" })], "budget", 10000, NOW))).toBeNull();
    const rows = evaluate(
      [ch("A", { rate: "0.92", promoRate: "0.90" }), ch("B", { rate: "0.915" })],
      "budget",
      10000,
      NOW,
    );
    // 优惠未确认：A 按原价参与排名，优惠只作并排情景
    expect(bestChannel(rows)?.channel.name).toBe("B");
    expect(rows.find((r) => r.channel.name === "A")!.promoValue).toBeCloseTo(10000 / 0.9, 2);
  });

  it("现钞与跨境汇款混排时不给“最划算”；市场参考价不排名", () => {
    const rows = evaluate(
      [ch("A", { rate: "0.91", type: "cash" }), ch("B", { rate: "0.92", type: "account" }), ch("M", { rate: "0.90", type: "market" })],
      "budget",
      10000,
      NOW,
    );
    expect(bestChannel(rows)).toBeNull();
    expect(rows.find((r) => r.channel.name === "M")!.ranked).toBe(false);
  });
});

describe("银行官网牌价入口", () => {
  it("只列汇丰、渣打的官方站点，且只有公开牌价的标为公开", () => {
    for (const link of BANK_RATE_LINKS) {
      const host = new URL(link.url).hostname;
      expect(host.endsWith("hsbc.com.cn") || host.endsWith("hsbc.com.hk") || host.endsWith("sc.com")).toBe(true);
    }
    expect(BANK_RATE_LINKS.filter((l) => l.access === "public").map((l) => l.id)).toEqual(["hsbc-cn"]);
  });

  it("用银行入口新建的渠道报价为空、来源写明银行", () => {
    const c = channelFromBank("c9", BANK_RATE_LINKS[0], "2026-12-05T19:00");
    expect(c.rate).toBe("");
    expect(c.unit).toBe("cny_per_hkd");
    expect(c.source).toBe("汇丰银行（中国内地）官网牌价");
    expect(c.quotedAt).toBe("2026-12-05T19:00");
  });
});
