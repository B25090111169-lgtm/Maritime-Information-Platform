// 路由：对外链接沿用旧站带尾斜杠格式（首页例外），无尾斜杠地址同样可访问，
// 规范化时保留 query 与 hash。部署子目录只在明确配置 BASE_URL 时生效。

import {
  createRouter,
  createWebHistory,
  type RouteLocationNormalized,
  type RouteRecordRaw,
  type RouterScrollBehavior,
} from "vue-router";

export const ROUTE_NAMES = {
  home: "home",
  assistant: "assistant",
  category: "category",
  entry: "entry",
  countries: "countries",
  country: "country",
  paths: "paths",
  path: "path",
  ports: "ports",
  port: "port",
  providers: "providers",
  search: "search",
  sources: "sources",
  changelog: "changelog",
  updates: "updates",
  about: "about",
  submit: "submit",
  check: "check",
  fx: "fx",
  login: "login",
  account: "account",
  admin: "admin",
  localize: "localize",
  zhihu: "zhihu",
  notFound: "not-found",
} as const;

const routes: RouteRecordRaw[] = [
  { path: "/", name: ROUTE_NAMES.home, component: () => import("@/views/HomeView.vue") },
  {
    path: "/assistant/",
    name: ROUTE_NAMES.assistant,
    component: () => import("@/views/AssistantView.vue"),
  },
  {
    path: "/c/:slug/",
    name: ROUTE_NAMES.category,
    component: () => import("@/views/CategoryView.vue"),
  },
  { path: "/e/:slug/", name: ROUTE_NAMES.entry, component: () => import("@/views/EntryView.vue") },
  {
    path: "/country/",
    name: ROUTE_NAMES.countries,
    component: () => import("@/views/ExploreIndexView.vue"),
    props: { kind: "country" },
  },
  {
    path: "/country/:code/",
    name: ROUTE_NAMES.country,
    component: () => import("@/views/CountryView.vue"),
  },
  {
    path: "/p/",
    name: ROUTE_NAMES.paths,
    component: () => import("@/views/ExploreIndexView.vue"),
    props: { kind: "path" },
  },
  { path: "/p/:slug/", name: ROUTE_NAMES.path, component: () => import("@/views/PathView.vue") },
  {
    path: "/port/",
    name: ROUTE_NAMES.ports,
    component: () => import("@/views/PortIndexView.vue"),
  },
  {
    path: "/port/:slug/",
    name: ROUTE_NAMES.port,
    component: () => import("@/views/PortView.vue"),
  },
  {
    path: "/providers/",
    name: ROUTE_NAMES.providers,
    component: () => import("@/views/ProvidersView.vue"),
  },
  { path: "/search/", name: ROUTE_NAMES.search, component: () => import("@/views/SearchView.vue") },
  {
    path: "/sources/",
    name: ROUTE_NAMES.sources,
    component: () => import("@/views/SourcesView.vue"),
  },
  {
    path: "/changelog/",
    name: ROUTE_NAMES.changelog,
    component: () => import("@/views/ChangelogView.vue"),
  },
  {
    path: "/updates/",
    name: ROUTE_NAMES.updates,
    component: () => import("@/views/UpdatesView.vue"),
  },
  { path: "/about/", name: ROUTE_NAMES.about, component: () => import("@/views/AboutView.vue") },
  { path: "/submit/", name: ROUTE_NAMES.submit, component: () => import("@/views/SubmitView.vue") },
  { path: "/check/", name: ROUTE_NAMES.check, component: () => import("@/views/CheckView.vue") },
  { path: "/tools/fx/", name: ROUTE_NAMES.fx, component: () => import("@/views/FxView.vue") },
  { path: "/login/", name: ROUTE_NAMES.login, component: () => import("@/views/LoginView.vue") },
  { path: "/account/", name: ROUTE_NAMES.account, component: () => import("@/views/AccountView.vue") },
  { path: "/admin/", name: ROUTE_NAMES.admin, component: () => import("@/views/AdminView.vue") },
  {
    path: "/tools/localize/",
    name: ROUTE_NAMES.localize,
    component: () => import("@/views/LocalizeView.vue"),
  },
  {
    path: "/zhihu/",
    name: ROUTE_NAMES.zhihu,
    component: () => import("@/views/ZhihuView.vue"),
  },
  {
    path: "/:pathMatch(.*)*",
    name: ROUTE_NAMES.notFound,
    component: () => import("@/views/NotFoundView.vue"),
  },
];

/**
 * 把无尾斜杠的已知地址规范化成旧站格式，保留 query 与 hash；首页例外。
 * 路由匹配本身对尾斜杠宽松，两种写法都能访问；这里只统一最终地址。
 */
export function normalizeTrailingSlash(to: RouteLocationNormalized): string | null {
  const path = to.path;
  if (path === "/" || path.endsWith("/")) return null;
  const resolved = router.resolve({ path: `${path}/`, query: to.query, hash: to.hash });
  if (resolved.name === ROUTE_NAMES.notFound) return null;
  return resolved.fullPath;
}

const scrollBehavior: RouterScrollBehavior = (_to, _from, savedPosition) =>
  savedPosition ?? { top: 0 };

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior,
});

router.beforeEach((to) => {
  if (normalizeTrailingSlash(to) === null) return true;
  // 逐项传递 path / query / hash：把带 query 的整串塞进 path 会丢掉查询条件。
  return { path: `${to.path}/`, query: to.query, hash: to.hash, replace: true };
});

export default router;
