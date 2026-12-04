// 深浅色主题状态管理：默认跟随系统偏好（prefers-color-scheme），
// 手动切换后持久化至 localStorage，与 index.html 首屏防闪烁脚本保持同一键名。

import { readonly, ref } from "vue";

export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "abm-theme";

const currentTheme = ref<Theme>("light");
const hasExplicitPreference = ref(false);
let initialized = false;
let mediaCleanup: (() => void) | null = null;

function readStoredTheme(): Theme | null {
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === "light" || raw === "dark") return raw;
  } catch {
    // 隐私模式或受限环境可能禁止访问 localStorage
  }
  return null;
}

function writeStoredTheme(theme: Theme | null): void {
  try {
    if (theme === null) {
      window.localStorage.removeItem(THEME_STORAGE_KEY);
    } else {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    }
  } catch {
    // 忽略存储写入受限
  }
}

function getSystemTheme(): Theme {
  if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  return "light";
}

function applyThemeToDocument(theme: Theme): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
}

export function initTheme(): Theme {
  if (initialized) return currentTheme.value;
  initialized = true;

  const stored = typeof window !== "undefined" ? readStoredTheme() : null;
  if (stored) {
    hasExplicitPreference.value = true;
    currentTheme.value = stored;
  } else {
    hasExplicitPreference.value = false;
    currentTheme.value = getSystemTheme();
  }
  applyThemeToDocument(currentTheme.value);

  if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystemChange = (event: MediaQueryListEvent): void => {
      if (hasExplicitPreference.value) return;
      currentTheme.value = event.matches ? "dark" : "light";
      applyThemeToDocument(currentTheme.value);
    };
    if (typeof query.addEventListener === "function") {
      query.addEventListener("change", onSystemChange);
      mediaCleanup = () => query.removeEventListener("change", onSystemChange);
    }
  }

  return currentTheme.value;
}

export function setTheme(theme: Theme): void {
  hasExplicitPreference.value = true;
  currentTheme.value = theme;
  writeStoredTheme(theme);
  applyThemeToDocument(theme);
}

export function toggleTheme(): Theme {
  const next: Theme = currentTheme.value === "dark" ? "light" : "dark";
  setTheme(next);
  return next;
}

export function resetThemeForTests(): void {
  if (mediaCleanup) {
    mediaCleanup();
    mediaCleanup = null;
  }
  initialized = false;
  hasExplicitPreference.value = false;
  currentTheme.value = "light";
}

export function useTheme() {
  initTheme();
  return {
    theme: readonly(currentTheme),
    setTheme,
    toggleTheme,
  };
}
