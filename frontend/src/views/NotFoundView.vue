<script setup lang="ts">
// 站内 404：SPA 页面级未找到，与 API 的 HTTP 404 分开。
import AppIcon from "@/components/AppIcon.vue";
</script>

<template>
  <main class="page-shell not-found-page">
    <p class="eyebrow">
      404
    </p>
    <h1>页面未找到</h1>
    <p>该地址没有对应的公开内容，可能已变更或尚未发布。</p>
    <p class="async-state__actions">
      <RouterLink
        class="button-link"
        to="/"
      >
        返回首页
      </RouterLink>
      <RouterLink
        class="button-link button-link--quiet"
        to="/search/"
      >
        <AppIcon
          name="search"
          :size="20"
        />
        去搜索
      </RouterLink>
    </p>
  </main>
</template>
