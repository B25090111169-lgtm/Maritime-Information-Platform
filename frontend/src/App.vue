<script setup lang="ts">
// 应用骨架：跳转正文链接、页头、路由出口、页脚、回到顶部。
import BackToTop from "@/components/BackToTop.vue";
import SiteFooter from "@/components/SiteFooter.vue";
import SiteHeader from "@/components/SiteHeader.vue";
</script>

<template>
  <a
    class="skip-link"
    href="#main-content"
  >跳至正文</a>
  <SiteHeader />
  <div
    id="main-content"
    class="site-main"
    tabindex="-1"
  >
    <RouterView />
  </div>
  <SiteFooter />
  <BackToTop />
</template>
