<script setup lang="ts">
// 站内 404：SPA 页面级未找到，与 API 的 HTTP 404 分开。
import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";
</script>

<template>
  <main class="page-shell not-found-page">
    <p class="eyebrow">
      404
    </p>
    <h1>{{ t("notFound.title") }}</h1>
    <p>{{ t("notFound.text") }}</p>
    <p class="async-state__actions">
      <RouterLink
        class="button-link"
        to="/"
      >
        {{ t("notFound.home") }}
      </RouterLink>
      <RouterLink
        class="button-link button-link--quiet"
        to="/search/"
      >
        <AppIcon
          name="search"
          :size="20"
        />
        {{ t("notFound.search") }}
      </RouterLink>
    </p>
  </main>
</template>
