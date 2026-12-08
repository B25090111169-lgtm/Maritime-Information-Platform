import { afterEach, describe, expect, it, vi } from "vitest";
import {
  INTRO_STORAGE_KEY,
  mountPassIntro,
  shouldPlayIntro,
  tearPoints,
  type IntroEnv,
} from "@/intro/passIntro";

function memoryStorage(initial: Record<string, string> = {}) {
  const data = { ...initial };
  return {
    data,
    getItem: (k: string) => data[k] ?? null,
    setItem: (k: string, v: string) => {
      data[k] = v;
    },
  };
}

function env(over: Partial<IntroEnv> = {}): IntroEnv {
  return {
    pathname: "/Maritime-Information-Platform/",
    search: "",
    base: "/Maritime-Information-Platform/",
    reducedMotion: false,
    webdriver: false,
    storage: memoryStorage(),
    ...over,
  };
}

describe("shouldPlayIntro", () => {
  it("首页首次访问播放并写入会话标记，第二次不再播放", () => {
    const storage = memoryStorage();
    expect(shouldPlayIntro(env({ storage }))).toBe(true);
    expect(storage.data[INTRO_STORAGE_KEY]).toBe("1");
    expect(shouldPlayIntro(env({ storage }))).toBe(false);
  });

  it("非首页、减弱动效、自动化浏览器、无存储时不播放", () => {
    expect(shouldPlayIntro(env({ pathname: "/Maritime-Information-Platform/check/" }))).toBe(false);
    expect(shouldPlayIntro(env({ reducedMotion: true }))).toBe(false);
    expect(shouldPlayIntro(env({ webdriver: true }))).toBe(false);
    expect(shouldPlayIntro(env({ storage: null }))).toBe(false);
  });

  it("存储抛错时不播放", () => {
    const storage = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => undefined,
    };
    expect(shouldPlayIntro(env({ storage }))).toBe(false);
  });

  it("?intro=1 强制播放（减弱动效仍优先），?intro=0 关闭", () => {
    expect(shouldPlayIntro(env({ search: "?intro=1", webdriver: true, pathname: "/x/" }))).toBe(true);
    expect(shouldPlayIntro(env({ search: "?intro=1", reducedMotion: true }))).toBe(false);
    expect(shouldPlayIntro(env({ search: "?intro=0" }))).toBe(false);
  });

  it("根路径部署（自定义域名）也识别首页", () => {
    expect(shouldPlayIntro(env({ base: "/", pathname: "/" }))).toBe(true);
    expect(shouldPlayIntro(env({ base: "/", pathname: "/index.html" }))).toBe(true);
  });
});

describe("tearPoints", () => {
  it("从 0% 到 100% 交替上下", () => {
    const pts = tearPoints(3);
    expect(pts).toHaveLength(7);
    expect(pts[0]).toEqual({ x: 0, y: -1 });
    expect(pts[1].y).toBe(1);
    expect(pts.at(-1)?.x).toBe(100);
  });
});

describe("mountPassIntro", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    vi.useRealTimers();
  });

  function stubMatchMedia(narrow: boolean) {
    window.matchMedia = ((q: string) => ({ matches: narrow && q.includes("max-width") })) as never;
  }

  it("插入上下两半与撕线，超时后自动移除", () => {
    vi.useFakeTimers();
    stubMatchMedia(false);
    mountPassIntro();
    const root = document.querySelector(".pass-intro");
    expect(root).not.toBeNull();
    expect(root?.getAttribute("aria-hidden")).toBe("true");
    expect(document.querySelectorAll(".pass-intro__half")).toHaveLength(2);
    expect(document.querySelector(".pass-intro__scissors")).not.toBeNull();
    vi.advanceTimersByTime(1500);
    expect(document.querySelector(".pass-intro")).toBeNull();
  });

  it("窄屏用简化版，点击立即跳过", () => {
    vi.useFakeTimers();
    stubMatchMedia(true);
    mountPassIntro();
    const root = document.querySelector(".pass-intro") as HTMLElement;
    expect(root.classList.contains("pass-intro--lite")).toBe(true);
    expect(document.querySelector(".pass-intro__scissors")).toBeNull();
    root.dispatchEvent(new Event("pointerdown"));
    expect(root.classList.contains("is-skipped")).toBe(true);
    vi.advanceTimersByTime(200);
    expect(document.querySelector(".pass-intro")).toBeNull();
  });
});
