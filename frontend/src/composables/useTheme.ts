// 深浅色主题状态管理：视觉系统以蓝白浅色为默认主题；深色作为可选项保留，
// 手动切换后持久化至 localStorage，与 index.html 首屏防闪烁脚本保持同一键名。

import { readonly, ref } from "vue";

export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "abm-theme";

const DEFAULT_THEME: Theme = "light";

const currentTheme = ref<Theme>(DEFAULT_THEME);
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
    currentTheme.value = DEFAULT_THEME;
  }
  applyThemeToDocument(currentTheme.value);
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
  currentTheme.value = DEFAULT_THEME;
}

export function useTheme() {
  initTheme();
  return {
    theme: readonly(currentTheme),
    setTheme,
    toggleTheme,
  };
}
