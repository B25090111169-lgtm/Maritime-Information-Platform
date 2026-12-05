// 换汇与结算比较（CNY → HKD）：确定性计算，不调用模型、不联网、不保存。
// 报价统一换算成“每 1 HKD 需多少 CNY”；费用、时效未知或已过期的方案不参加排名。

export type ChannelType = "account" | "cash" | "remit" | "market";
export type QuoteUnit = "cny_per_hkd" | "cny_per_100hkd" | "hkd_per_cny";
export type FeeMode = "budget" | "extra" | "arrival";
export type FxMode = "budget" | "receive";

export const CHANNEL_LABELS: Record<ChannelType, string> = {
  account: "账户换汇",
  cash: "现钞",
  remit: "跨境汇款",
  market: "市场参考价（不排名）",
};

export const UNIT_LABELS: Record<QuoteUnit, string> = {
  cny_per_hkd: "每 1 HKD 需 X CNY",
  cny_per_100hkd: "每 100 HKD 需 X CNY（牌价常见写法）",
  hkd_per_cny: "每 1 CNY 可换 X HKD",
};

export const FEE_MODE_LABELS: Record<FeeMode, string> = {
  budget: "从预算里扣（CNY）",
  extra: "另外收取（CNY）",
  arrival: "从到账金额扣（HKD）",
};

export interface FxChannel {
  id: string;
  name: string;
  type: ChannelType;
  rate: string;
  unit: QuoteUnit;
  /** 空 = 未知 */
  fee: string;
  feeMode: FeeMode;
  /** 跨境汇款的中转行 / 收款行费用（HKD，从到账扣）；空 = 未知 */
  bankFee: string;
  /** 空 = 未知 */
  arrival: string;
  quotedAt: string;
  validUntil: string;
  source: string;
  promoRate: string;
  promoConfirmed: boolean;
  promoNote: string;
}

export function emptyChannel(id: string, name = ""): FxChannel {
  return {
    id,
    name,
    type: "account",
    rate: "",
    unit: "cny_per_hkd",
    fee: "",
    feeMode: "budget",
    bankFee: "",
    arrival: "",
    quotedAt: "",
    validUntil: "",
    source: "用户录入",
    promoRate: "",
    promoConfirmed: false,
    promoNote: "",
  };
}

/** 统一成“每 1 HKD 需多少 CNY”。非法输入返回 null。 */
export function cnyPerHkd(rate: string, unit: QuoteUnit): number | null {
  const value = Number(rate);
  if (!rate.trim() || !Number.isFinite(value) || value <= 0) return null;
  if (unit === "cny_per_hkd") return value;
  if (unit === "cny_per_100hkd") return value / 100;
  return 1 / value;
}

/** 近二十年 CNY/HKD 约在 0.79–0.94 之间；超出 0.7–1.0 多半是单位或方向读反了（把每 1 CNY 换多少 HKD 当成反向、把每 100 当每 1）。 */
export function rateLooksWrong(perHkd: number | null): boolean {
  return perHkd !== null && (perHkd < 0.7 || perHkd > 1.0);
}

const round2 = (value: number) => Math.round(value * 100) / 100;

export interface FxRow {
  channel: FxChannel;
  perHkd: number | null;
  /** 固定预算：净到账 HKD；固定到账：总付款 CNY */
  value: number | null;
  /** 优惠情景（资格未确认时只并排展示） */
  promoValue: number | null;
  ranked: boolean;
  excludedReason: string | null;
  warning: string | null;
}

function compute(
  mode: FxMode,
  amount: number,
  perHkd: number,
  fee: number,
  feeMode: FeeMode,
  bankFee: number,
): number | null {
  if (mode === "budget") {
    // 预算 = 你总共付出的人民币
    const cnyFee = feeMode === "arrival" ? 0 : fee;
    const hkdFee = (feeMode === "arrival" ? fee : 0) + bankFee;
    const net = (amount - cnyFee) / perHkd - hkdFee;
    return net > 0 ? round2(net) : null;
  }
  // 固定到账 HKD：需要付出的人民币总额
  const hkdFee = (feeMode === "arrival" ? fee : 0) + bankFee;
  const cnyFee = feeMode === "arrival" ? 0 : fee;
  return round2((amount + hkdFee) * perHkd + cnyFee);
}

export function evaluate(channels: FxChannel[], mode: FxMode, amount: number, now: string): FxRow[] {
  const rows: FxRow[] = channels.map((channel) => {
    const perHkd = cnyPerHkd(channel.rate, channel.unit);
    const feeKnown = channel.fee.trim() !== "" && Number(channel.fee) >= 0;
    const bankKnown = channel.type !== "remit" || (channel.bankFee.trim() !== "" && Number(channel.bankFee) >= 0);
    const fee = feeKnown ? Number(channel.fee) : 0;
    const bankFee = channel.type === "remit" && bankKnown ? Number(channel.bankFee) : 0;
    const value =
      perHkd !== null && amount > 0 ? compute(mode, amount, perHkd, fee, channel.feeMode, bankFee) : null;
    const promoPer = cnyPerHkd(channel.promoRate, channel.unit);
    const promoValue =
      promoPer !== null && amount > 0 ? compute(mode, amount, promoPer, fee, channel.feeMode, bankFee) : null;

    let excludedReason: string | null = null;
    if (channel.type === "market") excludedReason = "市场参考价只看走势，不参加排名";
    else if (perHkd === null) excludedReason = "报价未填或无效";
    else if (!feeKnown) excludedReason = "手续费未知";
    else if (!bankKnown) excludedReason = "中转行 / 收款行费用未知";
    else if (!channel.arrival.trim()) excludedReason = "到账时效未知";
    else if (channel.validUntil && channel.validUntil < now) excludedReason = "报价已过期";
    else if (!channel.validUntil) excludedReason = "未写报价有效期";
    else if (value === null) excludedReason = "费用超过预算";

    // 资格已确认的优惠才计入排名
    const useValue = channel.promoConfirmed && promoValue !== null ? promoValue : value;
    return {
      channel,
      perHkd,
      value: useValue,
      promoValue: channel.promoConfirmed ? null : promoValue,
      ranked: excludedReason === null,
      excludedReason,
      warning: rateLooksWrong(perHkd)
        ? "换算后每 1 HKD 约需 " + perHkd!.toFixed(4) + " CNY，明显偏离常见区间，请检查报价单位与方向"
        : null,
    };
  });

  const ranked = rows.filter((r) => r.ranked);
  ranked.sort((a, b) => (mode === "budget" ? b.value! - a.value! : a.value! - b.value!));
  return [...ranked, ...rows.filter((r) => !r.ranked)];
}

/** 参与排名的方案混了不同类型时提示：现钞、账户换汇、跨境汇款应分开比 */
export function mixedTypes(rows: FxRow[]): boolean {
  return new Set(rows.filter((r) => r.ranked).map((r) => r.channel.type)).size > 1;
}

/** 至少两家可排名且第一名唯一时才给“最划算” */
export function bestChannel(rows: FxRow[]): FxRow | null {
  const ranked = rows.filter((r) => r.ranked);
  if (ranked.length < 2 || mixedTypes(rows)) return null;
  if (ranked[0]!.value === ranked[1]!.value) return null;
  return ranked[0]!;
}

// ---------- 银行官网牌价入口（只放链接，不抓取、不转载数值） ----------
export interface BankRateLink {
  id: string;
  bank: string;
  region: string;
  url: string;
  /** 公开 = 不登录可看到牌价表；需登录 = 实时报价要登录网银 / App */
  access: "public" | "login";
  note: string;
  /** 在该页面上该读哪一格 */
  howToRead: string;
  /** 新建渠道时预填 */
  type: ChannelType;
  unit: QuoteUnit;
}

export const BANK_RATE_LINKS: BankRateLink[] = [
  {
    id: "hsbc-cn",
    bank: "汇丰银行",
    region: "中国内地",
    url: "https://www.services.cn-banking.hsbc.com.cn/PublicContent/common/rate/zh/exchange-rates.html",
    access: "public",
    note: "公开牌价表，每日更新，页面标注“最后更新时间”。",
    howToRead: "看“港币 (HKD)”行的“卖出价”：现汇对应账户换汇，现钞对应取现钞。表内是“每 1 HKD 需 X CNY”。",
    type: "account",
    unit: "cny_per_hkd",
  },
  {
    id: "hsbc-hk",
    bank: "汇丰银行",
    region: "中国香港",
    url: "https://www.hsbc.com.hk/zh-cn/investments/products/foreign-exchange/currency-rate/",
    access: "login",
    note: "官网不公开实时牌价，需登录网银或 HSBC HK App 查看。",
    howToRead: "登录后看人民币兑港币的报价，注意页面标示的是每 1 还是每 100 单位。",
    type: "account",
    unit: "cny_per_hkd",
  },
  {
    id: "sc-cn",
    bank: "渣打银行",
    region: "中国内地",
    url: "https://www.sc.com/cn/foreign-exchange/foreign-currency-conversion/",
    access: "login",
    note: "官网只写“外汇市场实时报价”，不公开牌价表，需登录网银或渣打中国 App。",
    howToRead: "登录后在结售汇页面看购汇港币的价格。",
    type: "account",
    unit: "cny_per_hkd",
  },
  {
    id: "sc-hk",
    bank: "渣打银行",
    region: "中国香港",
    url: "https://www.sc.com/hk/zh/investment/foreign-exchange/",
    access: "login",
    note: "官网不公开实时牌价，需登录网银或 SC Mobile 查看。",
    howToRead: "登录后看人民币兑港币的报价，注意报价方向和单位。",
    type: "account",
    unit: "cny_per_hkd",
  },
];

/** 用某家银行的牌价入口新建一个待填报价的渠道。 */
export function channelFromBank(id: string, link: BankRateLink, quotedAt: string): FxChannel {
  return {
    ...emptyChannel(id, `${link.bank}（${link.region}）`),
    type: link.type,
    unit: link.unit,
    quotedAt,
    source: `${link.bank}（${link.region}）官网牌价`,
  };
}
