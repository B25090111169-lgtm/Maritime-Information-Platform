import { afterEach, describe, expect, it } from "vitest";
import { nextTick } from "vue";
import { mount } from "@vue/test-utils";
import { STORAGE_KEY, locale, setLocale, t } from "@/i18n";
import zh from "@/i18n/zh";
import en from "@/i18n/en";
import pt from "@/i18n/pt";
import LanguageSwitch from "@/components/LanguageSwitch.vue";
import { countryName } from "@/data/countries";

function keys(node: unknown, prefix = ""): string[] {
  if (typeof node === "string") return [prefix];
  return Object.entries(node as Record<string, unknown>).flatMap(([k, v]) =>
    keys(v, prefix ? `${prefix}.${k}` : k),
  );
}

afterEach(() => setLocale("zh"));

describe("界面多语言", () => {
  it("三种语言的文案键完全一致，且没有空串", () => {
    const base = keys(zh).sort();
    expect(keys(en).sort()).toEqual(base);
    expect(keys(pt).sort()).toEqual(base);
    for (const k of base) {
      expect(t(k)).not.toBe("");
    }
  });

  it("默认中文，切换后即时返回对应语言并替换占位符", () => {
    expect(locale.value).toBe("zh");
    expect(t("header.cta")).toBe("开始核查");
    setLocale("en");
    expect(t("header.cta")).toBe("Start check");
    expect(t("check.tasks", { n: 3 })).toBe("3 to-dos · with source links");
    setLocale("pt");
    expect(t("header.cta")).toBe("Verificar");
    expect(t("no.such.key")).toBe("no.such.key");
  });

  it("所选语言写入 localStorage，并同步 <html lang>", async () => {
    setLocale("pt");
    await nextTick();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBe("pt");
    expect(document.documentElement.lang).toBe("pt");
    setLocale("zh");
    await nextTick();
    expect(document.documentElement.lang).toBe("zh-CN");
  });

  it("国家名随语言切换", () => {
    expect(countryName("MZ", "莫桑比克")).toBe("莫桑比克");
    setLocale("en");
    expect(countryName("MZ", "莫桑比克")).toBe("Mozambique");
    setLocale("pt");
    expect(countryName("MZ", "莫桑比克")).toBe("Moçambique");
  });

  it("语言按钮三等分，点击切换并标记选中项", async () => {
    const wrapper = mount(LanguageSwitch);
    const buttons = wrapper.findAll("[data-lang]");
    expect(buttons.map((b) => b.text())).toEqual(["中文", "EN", "PT"]);
    expect(buttons[0]!.attributes("aria-pressed")).toBe("true");
    await buttons[1]!.trigger("click");
    expect(locale.value).toBe("en");
    expect(buttons[1]!.attributes("aria-pressed")).toBe("true");
    expect(buttons[0]!.attributes("aria-pressed")).toBe("false");
  });
});
