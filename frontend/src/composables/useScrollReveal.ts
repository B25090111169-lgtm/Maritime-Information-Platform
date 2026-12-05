// 滚动渐显：区块和卡片滚动进入视口时淡入并轻微上移，只播放一次。
//
// 兼容与兜底：
// - 用 IntersectionObserver，不依赖 animation-timeline，主流浏览器都能用；
// - 内容默认可见：只有脚本确认能播放时，才给元素加 data-reveal="pending" 把它先藏起来。
//   不支持 IntersectionObserver、用户开了“减少动态效果”、或没有 JS 时，什么都不藏；
// - 打印前、以及元素在视口上方（例如锚点跳转到页面中部）时直接显示；
// - 播完后移除 data-reveal，卡片自己的悬停过渡不受影响。
//
// 异步加载的内容（数据读完才渲染的卡片）由 MutationObserver 接住，路由切换后同样生效。

/** 参与渐显的元素：分带标题、各类卡片与列表项、详情页的分节 */
export const REVEAL_SELECTOR = [
  ".home-band .section-heading",
  ".home-band .entry-meta-note",
  ".home-search .search-box",
  ".home-search__quick",
  ".control-card",
  ".category-index li",
  ".path-index article",
  ".change-list > li",
  ".verification-register",
  ".section-more",
  ".port-index__item",
  ".provider-card",
  ".country-section",
  ".port-page__section",
  ".trust-section",
  ".check-block",
  "[data-entry-card]",
  ".updates-source",
  ".updates-list > li",
].join(",");

/** 同一批出现的兄弟元素依次错开，最多错开到第 6 个 */
const STAGGER_MS = 70;
const STAGGER_MAX = 6;
const DURATION_MS = 700;

type Cleanup = () => void;

export function prefersReducedMotion(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export function canReveal(): boolean {
  return typeof window !== "undefined" && "IntersectionObserver" in window && !prefersReducedMotion();
}

/**
 * 在 root 内启动滚动渐显，返回清理函数。不满足条件时什么都不做（内容保持原样可见）。
 */
export function startScrollReveal(root: HTMLElement = document.body): Cleanup {
  if (!canReveal()) return () => {};

  const timers = new Set<number>();
  const seen = new WeakSet<Element>();

  function finish(el: HTMLElement): void {
    el.removeAttribute("data-reveal");
    el.style.removeProperty("--reveal-delay");
  }

  function show(el: HTMLElement, delay: number): void {
    el.style.setProperty("--reveal-delay", `${delay}ms`);
    el.setAttribute("data-reveal", "shown");
    const t = window.setTimeout(() => {
      timers.delete(t);
      finish(el);
    }, DURATION_MS + delay + 50);
    timers.add(t);
  }

  const io = new IntersectionObserver(
    (entries) => {
      // 同一次回调里进入视口的元素按 DOM 顺序错开
      const visible = entries
        .filter((e) => e.isIntersecting || e.boundingClientRect.bottom < 0)
        .map((e) => e.target as HTMLElement);
      visible.forEach((el, index) => {
        io.unobserve(el);
        const delay = Math.min(index, STAGGER_MAX) * STAGGER_MS;
        show(el, delay);
      });
    },
    { rootMargin: "0px 0px -8% 0px", threshold: 0.08 },
  );

  function register(el: Element): void {
    if (seen.has(el) || !(el instanceof HTMLElement)) return;
    seen.add(el);
    // 外层已经在渐显的，里面的不再单独渐显，避免叠加
    if (el.parentElement?.closest("[data-reveal]")) return;
    // 已经在视口上方的元素（锚点跳转、返回时恢复滚动位置）直接显示，不再藏
    if (el.getBoundingClientRect().bottom < 0) return;
    el.setAttribute("data-reveal", "pending");
    io.observe(el);
  }

  function scan(node: ParentNode): void {
    if (node instanceof Element && node.matches(REVEAL_SELECTOR)) register(node);
    node.querySelectorAll(REVEAL_SELECTOR).forEach(register);
  }

  scan(root);

  const mo = new MutationObserver((mutations) => {
    for (const m of mutations) {
      m.addedNodes.forEach((n) => {
        if (n instanceof Element) scan(n);
      });
    }
  });
  mo.observe(root, { childList: true, subtree: true });

  function revealAll(): void {
    root.querySelectorAll<HTMLElement>('[data-reveal="pending"]').forEach((el) => {
      io.unobserve(el);
      finish(el);
    });
  }
  window.addEventListener("beforeprint", revealAll);

  return () => {
    mo.disconnect();
    io.disconnect();
    window.removeEventListener("beforeprint", revealAll);
    timers.forEach((t) => window.clearTimeout(t));
    revealAll();
    root.querySelectorAll<HTMLElement>("[data-reveal]").forEach(finish);
  };
}
