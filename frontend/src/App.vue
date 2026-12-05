<script setup lang="ts">
// 应用骨架：跳转正文链接、页头、路由出口、页脚、回到顶部；正文区启用滚动渐显。
import { onBeforeUnmount, onMounted, ref } from "vue";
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
</script>

<template>
  <a
    class="skip-link"
    href="#main-content"
  >跳至正文</a>
  <SiteHeader />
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
