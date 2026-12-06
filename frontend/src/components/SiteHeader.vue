<script setup lang="ts">
// 页头：品牌、主导航、提交线索；下方是国别与路径快捷入口。
// 主导航里“国别内容”“出运核查”“办理路径”带下拉菜单：桌面端鼠标悬停展开，触屏和键盘点旁边的箭头展开。
// 菜单面板放在导航条外面、页头底边下方通栏显示，手机上导航条横滑时也不会被裁掉。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import FlagIcon from "@/components/FlagIcon.vue";
import { EXAMPLE_QUERY } from "@/check/engine";
import { countryEnglish } from "@/data/countries";
import { MEMBERSHIP_ENABLED } from "@/api/member";
import { useSession } from "@/composables/session";

const session = useSession();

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

// ---------- 下拉菜单 ----------
type MenuKey = "country" | "check" | "path";
interface MenuItem {
  label: string;
  hint?: string;
  to: string | { path: string; query: Record<string, string> };
  flag?: string;
}
interface Menu {
  title: string;
  items: MenuItem[];
  all?: { label: string; to: string };
}

const MENU_LABELS: Record<MenuKey, string> = {
  country: "国别内容",
  check: "出运核查",
  path: "办理路径",
};

const menus = computed<Record<MenuKey, Menu>>(() => ({
  country: {
    title: "按进口国查看要求",
    items: (catalog.value?.countries ?? []).map((c) => ({
      label: c.name,
      hint: countryEnglish(c.code),
      to: `/country/${c.code}/`,
      flag: c.code,
    })),
    all: { label: "全部国别与核心管控", to: "/country/" },
  },
  check: {
    title: "工具",
    items: [
      { label: "开始出运核查", hint: "选进口国和品类，得到结论与待办", to: "/check/" },
      {
        label: "看示例：瓷砖 → 乌干达",
        hint: "两港对照、复制清单",
        to: { path: "/check/", query: { ...EXAMPLE_QUERY } },
      },
      { label: "换汇比较", hint: "人民币 → 港币，同一口径比较到账", to: "/tools/fx/" },
    ],
  },
  path: {
    title: "按办理顺序浏览",
    items: (catalog.value?.paths ?? []).map((p) => ({ label: p.title, to: `/p/${p.slug}/` })),
    all: { label: "全部办理路径", to: "/p/" },
  },
}));

const openMenu = ref<MenuKey | null>(null);
const header = ref<HTMLElement | null>(null);
let closeTimer: number | undefined;

function canHover(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(hover: hover) and (pointer: fine)").matches
  );
}

function cancelClose() {
  window.clearTimeout(closeTimer);
}

function onNavHover(event: MouseEvent) {
  if (!canHover()) return;
  cancelClose();
  const key = (event.target as Element).closest<HTMLElement>("[data-menu]")?.dataset.menu as
    | MenuKey
    | undefined;
  openMenu.value = key ?? null;
}

function scheduleClose() {
  if (!canHover()) return;
  cancelClose();
  closeTimer = window.setTimeout(() => {
    openMenu.value = null;
  }, 180);
}

function toggleMenu(key: MenuKey) {
  cancelClose();
  openMenu.value = openMenu.value === key ? null : key;
}

function onDocClick(event: MouseEvent) {
  if (openMenu.value && header.value && !header.value.contains(event.target as Node)) {
    openMenu.value = null;
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && openMenu.value) {
    const key = openMenu.value;
    openMenu.value = null;
    header.value?.querySelector<HTMLElement>(`[data-menu-toggle="${key}"]`)?.focus();
  }
}

watch(
  () => route.fullPath,
  () => {
    openMenu.value = null;
  },
);

onBeforeUnmount(() => {
  document.removeEventListener("click", onDocClick);
  document.removeEventListener("keydown", onKeydown);
  cancelClose();
});

onMounted(async () => {
  document.addEventListener("click", onDocClick);
  document.addEventListener("keydown", onKeydown);
  try {
    catalog.value = await api.catalog();
  } catch {
    catalog.value = null; // 导航降级为默认入口，不阻塞页面
  }
});
</script>

<template>
  <header
    ref="header"
    class="site-header"
    :class="{ 'has-open-menu': openMenu }"
    @mouseleave="scheduleClose"
    @mouseenter="cancelClose"
  >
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
        <span class="site-header__brand-name">出海出运核查工具</span>
      </RouterLink>
      <div class="site-header__actions">
        <RouterLink
          v-if="MEMBERSHIP_ENABLED"
          class="header-account"
          :to="session.user.value ? '/account/' : '/login/'"
          data-header-account
        >
          {{ session.user.value ? (session.user.value.membership.active ? "我的会员" : "我的账号") : "登录" }}
        </RouterLink>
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
        @mouseover="onNavHover"
      >
        <RouterLink to="/">
          首页
        </RouterLink>
        <RouterLink
          to="/assistant/"
          data-nav-assistant
        >
          决策助手
        </RouterLink>
        <span
          class="nav-item"
          data-menu="country"
          :class="{ 'is-open': openMenu === 'country' }"
        >
          <RouterLink
            to="/country/"
            :class="{ 'is-section-active': inCountry }"
          >
            国别内容
          </RouterLink>
          <button
            type="button"
            class="nav-item__toggle"
            :aria-expanded="openMenu === 'country'"
            aria-controls="site-nav-menu"
            data-menu-toggle="country"
            @click="toggleMenu('country')"
          >
            <AppIcon
              name="chevron-down"
              :size="16"
            />
            <span class="visually-hidden">展开{{ MENU_LABELS.country }}菜单</span>
          </button>
        </span>
        <span
          class="nav-item"
          data-menu="check"
          :class="{ 'is-open': openMenu === 'check' }"
        >
          <RouterLink
            to="/check/"
            data-nav-check
          >
            出运核查
          </RouterLink>
          <button
            type="button"
            class="nav-item__toggle"
            :aria-expanded="openMenu === 'check'"
            aria-controls="site-nav-menu"
            data-menu-toggle="check"
            @click="toggleMenu('check')"
          >
            <AppIcon
              name="chevron-down"
              :size="16"
            />
            <span class="visually-hidden">展开{{ MENU_LABELS.check }}菜单</span>
          </button>
        </span>
        <RouterLink
          to="/tools/fx/"
          data-nav-fx
        >
          换汇比较
        </RouterLink>
        <RouterLink
          to="/updates/"
          data-nav-updates
        >
          官方动态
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
        <span
          class="nav-item"
          data-menu="path"
          :class="{ 'is-open': openMenu === 'path' }"
        >
          <RouterLink
            to="/p/"
            :class="{ 'is-section-active': inPath }"
          >
            办理路径
          </RouterLink>
          <button
            type="button"
            class="nav-item__toggle"
            :aria-expanded="openMenu === 'path'"
            aria-controls="site-nav-menu"
            data-menu-toggle="path"
            @click="toggleMenu('path')"
          >
            <AppIcon
              name="chevron-down"
              :size="16"
            />
            <span class="visually-hidden">展开{{ MENU_LABELS.path }}菜单</span>
          </button>
        </span>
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
    <div
      v-if="openMenu"
      id="site-nav-menu"
      class="nav-menu"
      :data-nav-menu="openMenu"
      @mouseenter="cancelClose"
    >
      <div class="site-header__inner nav-menu__inner">
        <p class="nav-menu__title">
          <span>{{ MENU_LABELS[openMenu] }}</span>
          {{ menus[openMenu].title }}
        </p>
        <ul class="nav-menu__list">
          <li
            v-for="item in menus[openMenu].items"
            :key="item.label"
          >
            <RouterLink :to="item.to">
              <FlagIcon
                v-if="item.flag"
                :code="item.flag"
                :width="27"
              />
              <span class="nav-menu__text">
                <span class="nav-menu__label">{{ item.label }}</span>
                <span
                  v-if="item.hint"
                  class="nav-menu__hint"
                >{{ item.hint }}</span>
              </span>
              <AppIcon
                name="chevron-right"
                :size="16"
              />
            </RouterLink>
          </li>
        </ul>
        <RouterLink
          v-if="menus[openMenu].all"
          class="nav-menu__all"
          :to="menus[openMenu].all!.to"
        >
          {{ menus[openMenu].all!.label }}
          <AppIcon
            name="arrow-right"
            :size="16"
          />
        </RouterLink>
      </div>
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
