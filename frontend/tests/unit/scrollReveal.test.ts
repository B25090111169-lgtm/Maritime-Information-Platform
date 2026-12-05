import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startScrollReveal } from "@/composables/useScrollReveal";

type Callback = (entries: Partial<IntersectionObserverEntry>[]) => void;

class FakeIO {
  static last: FakeIO | null = null;
  observed = new Set<Element>();
  constructor(public cb: Callback) {
    FakeIO.last = this;
  }
  observe(el: Element) {
    this.observed.add(el);
  }
  unobserve(el: Element) {
    this.observed.delete(el);
  }
  disconnect() {
    this.observed.clear();
  }
  enter(els: Element[]) {
    this.cb(
      els.map((target) => ({
        target,
        isIntersecting: true,
        boundingClientRect: { bottom: 100 } as DOMRectReadOnly,
      })),
    );
  }
}

function mockMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((q: string) => ({ matches: reduce && q.includes("reduce") })),
  );
}

describe("滚动渐显", () => {
  let root: HTMLElement;

  beforeEach(() => {
    vi.useFakeTimers();
    root = document.createElement("div");
    root.innerHTML = `<ul class="control-cards"><li class="control-card">A</li><li class="control-card">B</li></ul>
      <section class="trust-section"><div data-entry-card>内层</div></section><p class="plain">不参与</p>`;
    document.body.appendChild(root);
  });

  afterEach(() => {
    root.remove();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    FakeIO.last = null;
  });

  it("不支持 IntersectionObserver 时什么都不藏", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    delete (window as unknown as Record<string, unknown>).IntersectionObserver;
    mockMotion(false);
    startScrollReveal(root);
    expect(root.querySelectorAll("[data-reveal]")).toHaveLength(0);
  });

  it("减少动态效果时什么都不藏", () => {
    vi.stubGlobal("IntersectionObserver", FakeIO);
    mockMotion(true);
    startScrollReveal(root);
    expect(root.querySelectorAll("[data-reveal]")).toHaveLength(0);
  });

  it("进入视口前隐藏，进入后依次显示，播完移除标记；外层渐显时内层不重复", () => {
    vi.stubGlobal("IntersectionObserver", FakeIO);
    mockMotion(false);
    const stop = startScrollReveal(root);
    const cards = [...root.querySelectorAll(".control-card")];
    expect(cards.every((c) => c.getAttribute("data-reveal") === "pending")).toBe(true);
    expect(root.querySelector("[data-entry-card]")?.hasAttribute("data-reveal")).toBe(false);
    expect(root.querySelector(".plain")?.hasAttribute("data-reveal")).toBe(false);

    FakeIO.last!.enter(cards);
    expect(cards[0].getAttribute("data-reveal")).toBe("shown");
    expect((cards[1] as HTMLElement).style.getPropertyValue("--reveal-delay")).toBe("70ms");

    vi.advanceTimersByTime(2000);
    expect(cards.some((c) => c.hasAttribute("data-reveal"))).toBe(false);
    stop();
    expect(root.querySelectorAll("[data-reveal]")).toHaveLength(0);
  });

  it("异步渲染出来的卡片也会接上", async () => {
    vi.stubGlobal("IntersectionObserver", FakeIO);
    mockMotion(false);
    startScrollReveal(root);
    const late = document.createElement("article");
    late.className = "provider-card";
    root.appendChild(late);
    await Promise.resolve();
    expect(late.getAttribute("data-reveal")).toBe("pending");
  });
});
