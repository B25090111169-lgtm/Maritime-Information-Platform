import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  THEME_STORAGE_KEY,
  initTheme,
  resetThemeForTests,
  setTheme,
  toggleTheme,
  useTheme,
} from "@/composables/useTheme";

function mockMatchMedia(prefersDark: boolean): void {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: query === "(prefers-color-scheme: dark)" ? prefersDark : false,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

beforeEach(() => {
  resetThemeForTests();
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
  document.documentElement.style.colorScheme = "";
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useTheme", () => {
  it("无本地存储时默认浅色主题（不随系统深色偏好切换）", () => {
    mockMatchMedia(true);
    expect(initTheme()).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.style.colorScheme).toBe("light");
  });

  it("优先读取 localStorage 中已保存的主题并支持切换持久化", () => {
    mockMatchMedia(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    const { theme } = useTheme();
    expect(theme.value).toBe("dark");

    expect(toggleTheme()).toBe("light");
    expect(theme.value).toBe("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");

    setTheme("dark");
    expect(theme.value).toBe("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
  });

  it("遇到非法存储值时安全回退到默认浅色主题", () => {
    mockMatchMedia(false);
    window.localStorage.setItem(THEME_STORAGE_KEY, "invalid-value");
    expect(initTheme()).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
