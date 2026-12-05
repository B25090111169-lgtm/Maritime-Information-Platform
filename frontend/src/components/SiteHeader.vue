<script setup lang="ts">
// 页头：品牌、胶囊主导航（国别、港口、路径指向总览页）、提交线索；下方是国别与路径快捷入口。
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";

const catalog = ref<CatalogData | null>(null);
const route = useRoute();
// 进入任一国别 / 路径页时，主导航对应的大类也保持高亮
const inCountry = computed(() => route.path.startsWith("/country/"));
const inPath = computed(() => route.path.startsWith("/p/"));
// 港口与航运信息直接跳到外部站点（新窗口）；站内港口详情页仍可从国别卡片进入
const EXTERNAL = {
  ports: "https://www.trackipi.com/zh/ports/list/global/",
  shipping: "https://www.hifleet.com/",
} as const;
// 首页首屏已有常用查询和各国管控卡，不再重复显示快捷入口条
const isHome = computed(() => route.path === "/");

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
        >
          <!-- 品牌标记：错缝砌块，线性 1.6px，与图标体系一致 -->
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M3 19h18M3 14h18M3 9h18M3 9v10M21 9v10M9 14v5M15 14v5M12 9v5M7 9V5h10v4" />
          </svg>
        </span>
        <span class="site-header__brand-name">非洲建材出海决策知识库</span>
      </RouterLink>
      <div class="site-header__actions">
        <RouterLink
          class="header-cta"
          to="/submit/"
        >
          提交线索
        </RouterLink>
      </div>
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
          to="/check/"
          data-nav-check
        >
          出运核查
        </RouterLink>
        <RouterLink
          to="/tools/fx/"
          data-nav-fx
        >
          换汇比较
        </RouterLink>
        <a
          :href="EXTERNAL.ports"
          target="_blank"
          rel="noopener noreferrer"
          data-external-nav="ports"
        >
          港口
          <AppIcon
            name="external-link"
            :size="16"
          />
          <span class="visually-hidden">（在新窗口打开 TrackiPi 全球港口列表）</span>
        </a>
        <a
          :href="EXTERNAL.shipping"
          target="_blank"
          rel="noopener noreferrer"
          data-external-nav="shipping"
        >
          航运信息
          <AppIcon
            name="external-link"
            :size="16"
          />
          <span class="visually-hidden">（在新窗口打开 HiFleet 船舶与航线信息）</span>
        </a>
        <RouterLink
          to="/p/"
          :class="{ 'is-section-active': inPath }"
        >
          办理路径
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
    v-if="catalog && !isHome"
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
        ><AppIcon
          name="globe"
          :size="16"
        />国别</span>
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
        ><AppIcon
          name="route"
          :size="16"
        />路径</span>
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
