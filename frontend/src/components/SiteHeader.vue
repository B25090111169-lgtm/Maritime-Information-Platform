<script setup lang="ts">
// 页头：INTERCONTINENTAL PASS 字标、主导航、「开始核查」主按钮；首页透明覆盖在海报首屏上，内页为深海军蓝通栏。
// 主导航里“国别内容”“出运核查”“办理路径”带下拉菜单：桌面端鼠标悬停展开，触屏和键盘点旁边的箭头展开。
// 菜单面板放在导航条外面、页头底边下方通栏显示，手机上导航条横滑时也不会被裁掉。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import FlagIcon from "@/components/FlagIcon.vue";
import { EXAMPLE_QUERY } from "@/check/engine";
import { countryEnglish, countryName } from "@/data/countries";
import LanguageSwitch from "@/components/LanguageSwitch.vue";
import { locale, t } from "@/i18n";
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

// ---------- 窄屏收纳：桌面导航放不下时，把次要入口收进「更多」 ----------
// 1024–1440 宽、外文标签较长时，导航整条放不下会压到字标和右侧按钮。
// 按优先级从低到高（关于 → 搜索 → 服务商 → 航运信息 → 港口 → 需求发现 → 官方动态）逐个收起，
// 直到导航放得下；收起的项按原顺序出现在「更多」下拉里。手机端导航本来就单行横滑，不收纳。
type CollapsibleKey = "updates" | "zhihu" | "ports" | "shipping" | "providers" | "search" | "about";
const COLLAPSE_ORDER: CollapsibleKey[] = [
  "about",
  "search",
  "providers",
  "shipping",
  "ports",
  "zhihu",
  "updates",
];
const NAV_ORDER: CollapsibleKey[] = [
  "updates",
  "zhihu",
  "ports",
  "shipping",
  "providers",
  "search",
  "about",
];
const COLLAPSIBLE_TARGET: Record<CollapsibleKey, { to?: string; href?: string }> = {
  updates: { to: "/updates/" },
  zhihu: { to: "/zhihu/" },
  ports: { href: EXTERNAL.ports },
  shipping: { href: EXTERNAL.shipping },
  providers: { to: "/providers/" },
  search: { to: "/search/" },
  about: { to: "/about/" },
};

const collapsedCount = ref(0);
const collapsed = computed(() => new Set(COLLAPSE_ORDER.slice(0, collapsedCount.value)));
const isCollapsed = (key: CollapsibleKey) => collapsed.value.has(key);
const moreActive = computed(() =>
  [...collapsed.value].some((key) => {
    const to = COLLAPSIBLE_TARGET[key].to;
    return to !== undefined && route.path.startsWith(to);
  }),
);

const DESKTOP_QUERY = "(min-width: 64rem)";
// 导航与字标、右侧按钮组之间至少留出的空隙（px）
const FIT_SLACK = 8;

function navFits(): boolean {
  const nav = mainNav.value;
  const top = nav?.parentElement;
  if (!nav || !top) return true;
  const brand = top.querySelector<HTMLElement>(".site-header__brand");
  const actions = top.querySelector<HTMLElement>(".site-header__actions");
  const style = getComputedStyle(top);
  const gap = parseFloat(style.columnGap) || 0;
  const available =
    top.clientWidth -
    (parseFloat(style.paddingLeft) || 0) -
    (parseFloat(style.paddingRight) || 0) -
    (brand?.scrollWidth ?? 0) -
    (actions?.getBoundingClientRect().width ?? 0) -
    gap * 2 -
    FIT_SLACK;
  let used = 0;
  for (const child of Array.from(nav.children) as HTMLElement[]) {
    used += child.getBoundingClientRect().width;
  }
  used += (parseFloat(getComputedStyle(nav).columnGap) || 0) * Math.max(0, nav.children.length - 1);
  return used <= available;
}

let fitting = false;
async function fitNav() {
  if (fitting) return;
  fitting = true;
  try {
    const desktop =
      typeof window.matchMedia === "function" && window.matchMedia(DESKTOP_QUERY).matches;
    collapsedCount.value = 0;
    await nextTick();
    if (!desktop) return;
    while (!navFits() && collapsedCount.value < COLLAPSE_ORDER.length) {
      collapsedCount.value += 1;
      await nextTick();
    }
  } finally {
    fitting = false;
  }
}

let resizeObserver: ResizeObserver | undefined;
let fitFrame = 0;
function scheduleFit() {
  window.cancelAnimationFrame(fitFrame);
  fitFrame = window.requestAnimationFrame(() => void fitNav());
}

watch(locale, scheduleFit, { flush: "post" });


// ---------- 下拉菜单 ----------
type MenuKey = "country" | "check" | "path" | "more";
interface MenuItem {
  label: string;
  hint?: string;
  to?: string | { path: string; query: Record<string, string> };
  href?: string;
  flag?: string;
}
interface Menu {
  title: string;
  items: MenuItem[];
  all?: { label: string; to: string };
}

const MENU_LABELS = computed<Record<MenuKey, string>>(() => ({
  country: t("header.nav.country"),
  check: t("header.nav.check"),
  path: t("header.nav.path"),
  more: t("header.nav.more"),
}));

const menus = computed<Record<MenuKey, Menu>>(() => ({
  country: {
    title: t("header.menu.countryTitle"),
    items: (catalog.value?.countries ?? []).map((c) => ({
      label: countryName(c.code, c.name),
      hint: locale.value === "zh" ? countryEnglish(c.code) : c.name,
      to: `/country/${c.code}/`,
      flag: c.code,
    })),
    all: { label: t("header.menu.countryAll"), to: "/country/" },
  },
  check: {
    title: t("header.menu.checkTitle"),
    items: [
      { label: t("header.menu.checkStart"), hint: t("header.menu.checkStartHint"), to: "/check/" },
      {
        label: t("header.menu.checkExample"),
        hint: t("header.menu.checkExampleHint"),
        to: { path: "/check/", query: { ...EXAMPLE_QUERY } },
      },
      { label: t("header.menu.fx"), hint: t("header.menu.fxHint"), to: "/tools/fx/" },
      { label: t("header.menu.localize"), hint: t("header.menu.localizeHint"), to: "/tools/localize/" },
      { label: t("header.menu.zhihu"), hint: t("header.menu.zhihuHint"), to: "/zhihu/" },
    ],
  },
  path: {
    title: t("header.menu.pathTitle"),
    items: (catalog.value?.paths ?? []).map((p) => ({ label: p.title, to: `/p/${p.slug}/` })),
    all: { label: t("header.menu.pathAll"), to: "/p/" },
  },
  more: {
    title: t("header.menu.moreTitle"),
    items: NAV_ORDER.filter((key) => collapsed.value.has(key)).map((key) => ({
      label: t(`header.nav.${key}`),
      hint: COLLAPSIBLE_TARGET[key].href ? t("header.menu.externalHint") : undefined,
      ...COLLAPSIBLE_TARGET[key],
    })),
  },
}));

const openMenu = ref<MenuKey | null>(null);
const header = ref<HTMLElement | null>(null);
let closeTimer: number | undefined;

// 放宽窗口后「更多」里没有项了，收起它的菜单
watch(collapsedCount, (n) => {
  if (n === 0 && openMenu.value === "more") openMenu.value = null;
});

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
  if (key && openMenu.value !== key) hoverOpened = key;
  openMenu.value = key ?? null;
}

function scheduleClose() {
  if (!canHover()) return;
  cancelClose();
  closeTimer = window.setTimeout(() => {
    openMenu.value = null;
  }, 180);
}

// 鼠标移上去菜单已经展开，紧接着的那一下点击不应把它又收起来
let hoverOpened: MenuKey | null = null;

function toggleMenu(key: MenuKey) {
  cancelClose();
  if (openMenu.value === key && hoverOpened === key) {
    hoverOpened = null;
    return;
  }
  hoverOpened = null;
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
  resizeObserver?.disconnect();
  window.cancelAnimationFrame(fitFrame);
});

onMounted(async () => {
  document.addEventListener("click", onDocClick);
  document.addEventListener("keydown", onKeydown);
  const top = mainNav.value?.parentElement;
  if (top && typeof ResizeObserver === "function") {
    resizeObserver = new ResizeObserver(scheduleFit);
    resizeObserver.observe(top);
  }
  scheduleFit();
  // 网页字体加载完后标签宽度会变，再量一次
  void document.fonts?.ready.then(scheduleFit);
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
    :class="{ 'has-open-menu': openMenu, 'site-header--overlay': isHome }"
    @mouseleave="scheduleClose"
    @mouseenter="cancelClose"
  >
    <div class="site-header__inner site-header__top">
      <RouterLink
        class="site-header__brand"
        to="/"
        :aria-label="t('header.brandAria')"
      >
        <span class="site-header__brand-en">INTERCONTINENTAL PASS</span>
        <span class="site-header__brand-zh">洲际通</span>
      </RouterLink>
      <div class="site-header__actions">
        <RouterLink
          class="header-cta"
          to="/check/"
          data-header-cta
        >
          {{ t("header.cta") }}
        </RouterLink>
        <LanguageSwitch />
      </div>
      <nav
        ref="mainNav"
        class="site-header__nav"
        :aria-label="t('header.navAria')"
        @mouseover="onNavHover"
      >
        <RouterLink to="/">
          {{ t("header.nav.home") }}
        </RouterLink>
        <RouterLink
          to="/assistant/"
          data-nav-assistant
        >
          {{ t("header.nav.assistant") }}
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
            {{ t("header.nav.country") }}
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
            <span class="visually-hidden">{{ t("header.expandMenu", { name: MENU_LABELS.country }) }}</span>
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
            {{ t("header.nav.check") }}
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
            <span class="visually-hidden">{{ t("header.expandMenu", { name: MENU_LABELS.check }) }}</span>
          </button>
        </span>
        <RouterLink
          to="/tools/fx/"
          data-nav-fx
        >
          {{ t("header.nav.fx") }}
        </RouterLink>
        <RouterLink
          to="/updates/"
          data-nav-updates
          :class="{ 'is-collapsed': isCollapsed('updates') }"
        >
          {{ t("header.nav.updates") }}
        </RouterLink>
        <RouterLink
          to="/zhihu/"
          data-nav-zhihu
          :class="{ 'is-collapsed': isCollapsed('zhihu') }"
        >
          {{ t("header.nav.zhihu") }}
        </RouterLink>
        <a
          :href="EXTERNAL.ports"
          target="_blank"
          rel="noopener noreferrer"
          data-external-nav="ports"
          :class="{ 'is-collapsed': isCollapsed('ports') }"
        >
          {{ t("header.nav.ports") }}
          <AppIcon
            name="external-link"
            :size="16"
          />
          <span class="visually-hidden">{{ t("header.nav.portsHidden") }}</span>
        </a>
        <a
          :href="EXTERNAL.shipping"
          target="_blank"
          rel="noopener noreferrer"
          data-external-nav="shipping"
          :class="{ 'is-collapsed': isCollapsed('shipping') }"
        >
          {{ t("header.nav.shipping") }}
          <AppIcon
            name="external-link"
            :size="16"
          />
          <span class="visually-hidden">{{ t("header.nav.shippingHidden") }}</span>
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
            {{ t("header.nav.path") }}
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
            <span class="visually-hidden">{{ t("header.expandMenu", { name: MENU_LABELS.path }) }}</span>
          </button>
        </span>
        <RouterLink
          to="/providers/"
          :class="{ 'is-collapsed': isCollapsed('providers') }"
        >
          {{ t("header.nav.providers") }}
        </RouterLink>
        <RouterLink
          to="/search/"
          :class="{ 'is-collapsed': isCollapsed('search') }"
        >
          {{ t("header.nav.search") }}
        </RouterLink>
        <RouterLink
          to="/about/"
          :class="{ 'is-collapsed': isCollapsed('about') }"
        >
          {{ t("header.nav.about") }}
        </RouterLink>
        <span
          v-show="collapsedCount > 0"
          class="nav-item nav-item--more"
          data-menu="more"
          data-nav-more
          :class="{ 'is-open': openMenu === 'more', 'is-section-active': moreActive }"
        >
          <button
            type="button"
            class="nav-more"
            :aria-expanded="openMenu === 'more'"
            aria-controls="site-nav-menu"
            data-menu-toggle="more"
            @click="toggleMenu('more')"
          >
            {{ t("header.nav.more") }}
            <AppIcon
              name="chevron-down"
              :size="16"
            />
          </button>
        </span>
        <RouterLink
          v-if="MEMBERSHIP_ENABLED"
          class="header-account"
          :to="session.user.value ? '/account/' : '/login/'"
          data-header-account
        >
          {{
            session.user.value
              ? t(session.user.value.membership.active ? "header.myMembership" : "header.myAccount")
              : t("header.login")
          }}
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
            <a
              v-if="item.href"
              :href="item.href"
              target="_blank"
              rel="noopener noreferrer"
            >
              <span class="nav-menu__text">
                <span class="nav-menu__label">{{ item.label }}</span>
                <span
                  v-if="item.hint"
                  class="nav-menu__hint"
                >{{ item.hint }}</span>
              </span>
              <AppIcon
                name="external-link"
                :size="16"
              />
            </a>
            <RouterLink
              v-else
              :to="item.to!"
            >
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
        :aria-label="t('header.subbarAria')"
      >
        <span
          class="country-nav__label"
          aria-hidden="true"
        ><AppIcon
          name="globe"
          :size="16"
        />{{ t("header.subbarCountry") }}</span>
        <RouterLink
          v-for="country in catalog.countries"
          :key="country.code"
          :to="`/country/${country.code}/`"
        >
          {{ countryName(country.code, country.name) }}
        </RouterLink>
        <span
          class="country-nav__label country-nav__label--sep"
          aria-hidden="true"
        ><AppIcon
          name="route"
          :size="16"
        />{{ t("header.subbarPath") }}</span>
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
