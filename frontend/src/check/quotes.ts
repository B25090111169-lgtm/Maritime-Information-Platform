// 用户录入的货代报价与船期：同口径时才比较，否则只并排展示并写明不可比原因。
// 不假设有供应商接口；数据只留在当前页面内存里，不上传、不保存。

export interface QuoteInput {
  port: string;
  portName: string;
  /** 总价；空 = 未填 */
  amount: string;
  currency: string;
  container: string;
  quantity: string;
  origin: string;
  destination: string;
  includes: string;
  validUntil: string;
  /** 全程天数；空 = 未填（null 不是零天） */
  days: string;
  daysSpan: string;
}

export function emptyQuote(port: string, portName: string): QuoteInput {
  return {
    port,
    portName,
    amount: "",
    currency: "USD",
    container: "40GP",
    quantity: "1",
    origin: "",
    destination: "",
    includes: "",
    validUntil: "",
    days: "",
    daysSpan: "起运港开船 → 目的地交货",
  };
}

export interface QuoteComparison {
  comparablePrice: boolean;
  comparableTime: boolean;
  reasons: string[];
  cheapest: string | null;
  fastest: string | null;
  currencies: string[];
}

const norm = (value: string) => value.trim().toLowerCase();

export function compareQuotes(quotes: QuoteInput[], today: string): QuoteComparison {
  const reasons: string[] = [];
  const currencies = [...new Set(quotes.map((q) => q.currency.trim().toUpperCase()).filter(Boolean))];
  if (quotes.length < 2) reasons.push("少于两份报价，无法比较");
  const filled = quotes.filter((q) => q.amount.trim() !== "" && Number(q.amount) > 0);
  if (filled.length < quotes.length) reasons.push("有港口未录入报价金额");
  if (currencies.length > 1) reasons.push(`币种不同（${currencies.join("、")}），需先按同一时点汇率换算`);
  const same = (field: keyof QuoteInput, label: string) => {
    const values = new Set(quotes.map((q) => norm(q[field])));
    if (values.size > 1) reasons.push(`${label}不一致`);
    if (quotes.some((q) => !q[field].trim())) reasons.push(`${label}未填`);
  };
  same("container", "箱型");
  same("quantity", "数量");
  same("origin", "起运地");
  same("destination", "交货地");
  same("includes", "费用包含项");
  for (const q of quotes) {
    if (!q.validUntil) reasons.push(`${q.portName}报价未写有效期`);
    else if (q.validUntil < today) reasons.push(`${q.portName}报价已过期（${q.validUntil}）`);
  }
  const uniqueReasons = [...new Set(reasons)];
  const comparablePrice = uniqueReasons.length === 0;

  const timeReasons: string[] = [];
  if (quotes.some((q) => q.days.trim() === "" || !(Number(q.days) > 0))) timeReasons.push("有港口未录入全程时效");
  if (new Set(quotes.map((q) => norm(q.daysSpan))).size > 1) timeReasons.push("时效起止点不一致");
  const comparableTime = quotes.length >= 2 && timeReasons.length === 0;

  const pick = (key: "amount" | "days") => {
    const sorted = [...quotes].sort((a, b) => Number(a[key]) - Number(b[key]));
    // 并列时不指定赢家
    if (sorted.length < 2 || Number(sorted[0]![key]) === Number(sorted[1]![key])) return null;
    return sorted[0]!.portName;
  };

  return {
    comparablePrice,
    comparableTime,
    reasons: [...uniqueReasons, ...timeReasons.map((r) => `时效：${r}`)],
    cheapest: comparablePrice ? pick("amount") : null,
    fastest: comparableTime ? pick("days") : null,
    currencies,
  };
}
