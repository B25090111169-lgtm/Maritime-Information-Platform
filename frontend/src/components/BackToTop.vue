<script setup lang="ts">
// 回到顶部：滚动超过约一屏半后出现在右下角；尊重“减少动态效果”偏好。
import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";
import { onBeforeUnmount, onMounted, ref } from "vue";

const visible = ref(false);

function onScroll() {
  visible.value = window.scrollY > window.innerHeight * 1.5;
}

function backToTop() {
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
  document.getElementById("main-content")?.focus({ preventScroll: true });
}

onMounted(() => {
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
});
onBeforeUnmount(() => window.removeEventListener("scroll", onScroll));
</script>

<template>
  <Transition name="back-to-top">
    <button
      v-if="visible"
      type="button"
      class="back-to-top"
      :aria-label="t('app.backToTop')"
      @click="backToTop"
    >
      <AppIcon name="arrow-up" />
    </button>
  </Transition>
</template>
