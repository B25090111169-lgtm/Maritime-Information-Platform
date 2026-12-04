<script setup lang="ts">
// 页头：保留原站默认国别 NG 与默认尼日利亚路径，并提供其余四国、两条路径的入口与深浅色主题切换。
import { onMounted, ref } from "vue";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";
import { useTheme } from "@/composables/useTheme";

const catalog = ref<CatalogData | null>(null);
const { theme, toggleTheme } = useTheme();

onMounted(async () => {
  try {
    catalog.value = await api.catalog();
  } catch {
    catalog.value = null; // 导航降级为默认入口，不阻塞页面
  }
});
</script>

<template>
  <header class="site-header">
    <div class="site-header__inner site-header__top">
      <RouterLink
        class="site-header__brand"
        to="/"
      >
        <span
          class="site-header__brand-mark"
          aria-hidden="true"
        >ABM</span>
        <span>非洲建材出海决策知识库</span>
      </RouterLink>
      <div class="site-header__actions">
        <nav
          class="site-header__nav"
          aria-label="主导航"
        >
          <RouterLink to="/">
            首页
          </RouterLink>
          <RouterLink to="/country/NG/">
            国别内容
          </RouterLink>
          <RouterLink to="/p/nigeria-building-materials-import/">
            路径
          </RouterLink>
          <RouterLink to="/providers/">
            服务商
          </RouterLink>
          <RouterLink to="/search/">
            搜索
          </RouterLink>
          <RouterLink to="/about/">
            关于
          </RouterLink>
        </nav>
        <button
          type="button"
          class="theme-toggle"
          data-theme-toggle
          :aria-pressed="theme === 'dark'"
          :aria-label="theme === 'dark' ? '切换为浅色主题' : '切换为深色主题'"
          @click="toggleTheme"
        >
          <span
            class="theme-toggle__icon"
            aria-hidden="true"
          >{{ theme === "dark" ? "☀" : "☾" }}</span>
          <span>{{ theme === "dark" ? "浅色" : "深色" }}</span>
        </button>
      </div>
    </div>
  </header>
  <div
    v-if="catalog"
    class="site-header__subbar"
  >
    <div class="site-header__inner">
      <nav
        class="country-nav"
        aria-label="国别与路径快捷入口"
      >
        <RouterLink
          v-for="country in catalog.countries"
          :key="country.code"
          :to="`/country/${country.code}/`"
        >
          {{ country.name }}（{{ country.code }}）
        </RouterLink>
        <RouterLink
          v-for="path in catalog.paths"
          :key="path.slug"
          :to="`/p/${path.slug}/`"
        >
          {{ path.title }}
        </RouterLink>
      </nav>
    </div>
  </div>
</template>
