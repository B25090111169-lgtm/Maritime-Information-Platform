<script setup lang="ts">
// 语言切换：放在页头「开始核查」下方。外层细描边圆角框里三等分：中文 / EN / PT。
// 嵌套圆角：内层按钮圆角 6px，内外间距 3px，外框圆角 9px，两条圆弧同心。
// 选中项白底蓝字；所选语言写入 localStorage，整站文案即时切换。
import { LOCALES, locale, setLocale, t, type Locale } from "@/i18n";

const LANG_ATTR: Record<Locale, string> = { zh: "zh-CN", en: "en", pt: "pt" };
const NAME_KEY: Record<Locale, string> = { zh: "lang.zhName", en: "lang.enName", pt: "lang.ptName" };
</script>

<template>
  <div
    class="lang-switch"
    role="group"
    :aria-label="t('lang.switchLabel')"
    data-lang-switch
  >
    <button
      v-for="code in LOCALES"
      :key="code"
      type="button"
      class="lang-switch__option"
      :class="{ 'is-active': locale === code }"
      :aria-pressed="locale === code"
      :lang="LANG_ATTR[code]"
      :title="t(NAME_KEY[code])"
      :data-lang="code"
      @click="setLocale(code)"
    >
      {{ t(`lang.${code}`) }}
    </button>
  </div>
</template>
