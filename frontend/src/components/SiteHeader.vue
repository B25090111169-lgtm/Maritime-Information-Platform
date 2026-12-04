<script setup lang="ts">
// 页头：主导航（国别、路径指向总览页）、国别与路径快捷入口、深浅色主题切换。
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";
import { useTheme } from "@/composables/useTheme";

const catalog = ref<CatalogData | null>(null);
const { theme, toggleTheme } = useTheme();
const route = useRoute();
// 进入任一国别 / 路径页时，主导航对应的大类也保持高亮
const inCountry = computed(() => route.path.startsWith("/country/"));
const inPath = computed(() => route.path.startsWith("/p/"));

// 导航条在手机上横向滚动：切换页面后把当前高亮项滚进可视区，避免高亮项藏在屏幕外
const mainNav = ref<HTMLElement | null>(null);
const quickNav = ref<HTMLElement | null>(null);

function revealActive(container: HTMLElement | null) {
  if (!container || container.scrollWidth <= container.clientWidth) return;
  const active = container.querySelector<HTMLElement>(
    ".router-link-active, .router-link-exact-active, .is-section-active",
  );
  if (!active) return;
  const left = active.offsetLeft - (container.clientWidth - active.offsetWidth) / 2;
  container.scrollTo({ left: Math.max(0, left), behavior: "auto" });
}

watch(
  [() => route.path, catalog],
  async () => {
    await nextTick();
    revealActive(mainNav.value);
    revealActive(quickNav.value);
  },
  { flush: "post" },
);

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
        <span class="theme-toggle__label">{{ theme === "dark" ? "浅色" : "深色" }}</span>
      </button>
      <nav
        ref="mainNav"
        class="site-header__nav"
        aria-label="主导航"
      >
        <RouterLink to="/">
          首页
        </RouterLink>
        <RouterLink
          to="/country/"
          :class="{ 'is-section-active': inCountry }"
        >
          国别内容
        </RouterLink>
        <RouterLink
          to="/p/"
          :class="{ 'is-section-active': inPath }"
        >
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
    </div>
  </header>
  <div
    v-if="catalog"
    class="site-header__subbar"
  >
    <div class="site-header__inner">
      <nav
        ref="quickNav"
        class="country-nav"
        aria-label="国别与路径快捷入口"
      >
        <span
          class="country-nav__label"
          aria-hidden="true"
        >国别</span>
        <RouterLink
          v-for="country in catalog.countries"
          :key="country.code"
          :to="`/country/${country.code}/`"
        >
          {{ country.name }}
        </RouterLink>
        <span
          class="country-nav__label country-nav__label--sep"
          aria-hidden="true"
        >路径</span>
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
