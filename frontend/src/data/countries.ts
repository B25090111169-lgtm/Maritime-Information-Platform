// 国家英文名（跑马灯与导航菜单用）。新增国家时在这里补一行，FlagIcon 里补一面旗。
export const COUNTRY_EN: Record<string, string> = {
  NG: "Nigeria",
  GH: "Ghana",
  KE: "Kenya",
  TZ: "Tanzania",
  UG: "Uganda",
  ZA: "South Africa",
};

export function countryEnglish(code: string): string {
  return COUNTRY_EN[code] ?? code;
}

// 国家中文名（官方动态等只拿到国家代码的地方用）
export const COUNTRY_ZH: Record<string, string> = {
  NG: "尼日利亚",
  GH: "加纳",
  KE: "肯尼亚",
  TZ: "坦桑尼亚",
  UG: "乌干达",
  ZA: "南非",
};

export function countryChinese(code: string): string {
  return COUNTRY_ZH[code] ?? code;
}
