// 界面多语言：简体中文（默认）/ English / Português。
// 不引第三方库：一个全局响应式 locale + t(key, params)。所选语言存 localStorage，切换后整站即时生效；
// 地址里带 ?lang=en|pt|zh 时优先使用（便于分享某一语言的页面），并同样记住。
// 文案以 zh.ts 为准，en.ts / pt.ts 必须有同样的键（类型检查保证）；缺失时回退中文，再回退键名。
import { ref, watch } from "vue";
import zh from "./zh";
import en from "./en";
import pt from "./pt";

export type Locale = "zh" | "en" | "pt";
export const LOCALES: readonly Locale[] = ["zh", "en", "pt"] as const;
export const STORAGE_KEY = "ip-locale";

/** <html lang> 与 Intl 用的 BCP 47 标签 */
export const HTML_LANG: Record<Locale, string> = { zh: "zh-CN", en: "en", pt: "pt" };

type Messages = typeof zh;
const MESSAGES: Record<Locale, Messages> = { zh, en, pt };

function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

function initialLocale(): Locale {
  if (typeof window === "undefined") return "zh";
  try {
    const fromUrl = new URLSearchParams(window.location.search).get("lang");
    if (isLocale(fromUrl)) return fromUrl;
  } catch {
    /* 忽略 */
  }
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (isLocale(saved)) return saved;
  } catch {
    /* 隐私模式下 localStorage 可能不可用 */
  }
  return "zh";
}

export const locale = ref<Locale>(initialLocale());

function applyLocale(value: Locale): void {
  if (typeof document !== "undefined") document.documentElement.lang = HTML_LANG[value];
  try {
    window.localStorage.setItem(STORAGE_KEY, value);
  } catch {
    /* 忽略 */
  }
}

if (typeof window !== "undefined") {
  applyLocale(locale.value);
  watch(locale, applyLocale);
}

export function setLocale(value: Locale): void {
  if (isLocale(value)) locale.value = value;
}

function lookup(messages: unknown, key: string): string | undefined {
  let node: unknown = messages;
  for (const part of key.split(".")) {
    if (node === null || typeof node !== "object") return undefined;
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === "string" ? node : undefined;
}

export type Params = Record<string, string | number>;

/** 取当前语言文案；{name} 占位符用 params 替换。读取了 locale，模板里调用会随语言切换自动刷新。 */
export function t(key: string, params?: Params): string {
  const raw = lookup(MESSAGES[locale.value], key) ?? lookup(MESSAGES.zh, key) ?? key;
  if (!params) return raw;
  return raw.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match,
  );
}

export function useI18n() {
  return { t, locale, setLocale };
}
