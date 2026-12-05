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
