// 国家英文名（跑马灯与导航菜单用）。新增国家时在这里补一行，FlagIcon 里补一面旗。
export const COUNTRY_EN: Record<string, string> = {
  NG: "Nigeria",
  GH: "Ghana",
  KE: "Kenya",
  TZ: "Tanzania",
  UG: "Uganda",
  ZA: "South Africa",
  AO: "Angola",
  MZ: "Mozambique",
  CV: "Cabo Verde",
  GW: "Guinea-Bissau",
  ST: "São Tomé and Príncipe",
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
  AO: "安哥拉",
  MZ: "莫桑比克",
  CV: "佛得角",
  GW: "几内亚比绍",
  ST: "圣多美和普林西比",
};

export function countryChinese(code: string): string {
  return COUNTRY_ZH[code] ?? code;
}
