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
