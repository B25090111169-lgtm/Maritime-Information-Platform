<script setup lang="ts">
// 应用骨架：跳转正文链接、页头、路由出口、页脚、回到顶部；正文区启用滚动渐显。
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { locale, t } from "@/i18n";
import { startScrollReveal } from "@/composables/useScrollReveal";
import BackToTop from "@/components/BackToTop.vue";
import SiteFooter from "@/components/SiteFooter.vue";
import SiteHeader from "@/components/SiteHeader.vue";

const main = ref<HTMLElement | null>(null);
let stopReveal: (() => void) | null = null;
onMounted(() => {
  if (main.value) stopReveal = startScrollReveal(main.value);
});
onBeforeUnmount(() => stopReveal?.());

// 非中文界面时，在页头下方说明翻译范围：界面已翻译的页面提示“法规正文仍为中文”，
// 尚未翻译的页面直说“本页为中文”。路由名单与 i18n/zh.ts 的翻译范围保持一致。
const TRANSLATED_ROUTES = new Set(["home", "check", "not-found"]);
const route = useRoute();
const notice = computed(() => {
  // 首页页头透明覆盖在封面上，提示条由 HomeView 放在封面下方
  if (locale.value === "zh" || !route.name || route.name === "home") return null;
  const lang = t(locale.value === "en" ? "lang.enName" : "lang.ptName");
  const translated = TRANSLATED_ROUTES.has(String(route.name));
  return {
    kind: translated ? "partial" : "untranslated",
    text: t(translated ? "notice.partial" : "notice.untranslated", { lang }),
  };
});
</script>

<template>
  <a
    class="skip-link"
    href="#main-content"
  >{{ t("app.skip") }}</a>
  <SiteHeader />
  <p
    v-if="notice"
    class="lang-notice"
    :class="`lang-notice--${notice.kind}`"
    role="note"
    :data-lang-notice="notice.kind"
  >
    <span class="lang-notice__inner">{{ notice.text }}</span>
  </p>
  <div
    id="main-content"
    ref="main"
    class="site-main"
    tabindex="-1"
  >
    <RouterView />
  </div>
  <SiteFooter />
  <BackToTop />
</template>
