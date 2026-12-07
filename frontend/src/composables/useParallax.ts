// 首页视差滚动：带 data-parallax="速度" 的元素随滚动按所在区块的位置平移，
// 速度为正时比页面滚得慢（落在后面），为负时比页面滚得快（浮在前面）。
// 只改 transform / opacity（写入 CSS 变量 --parallax-y、--parallax-fade），不触发重排；
// 滚动事件只排一帧 rAF，区块不在视口内时跳过计算。
// 以下情况完全不启用并清空变量：系统设置减弱动效、手机窄屏（< 48rem，避免地址栏伸缩抖动和低端机掉帧）。
import { onBeforeUnmount, onMounted, type Ref } from "vue";

const DISABLE_QUERY = "(prefers-reduced-motion: reduce), (max-width: 47.99rem)";
// 单个元素最大位移，防止超长区块里位移过大露出边缘
const MAX_SHIFT = 240;

export function useParallax(root: Ref<HTMLElement | null>): void {
  let items: { el: HTMLElement; speed: number; fade: boolean; section: HTMLElement }[] = [];
  let frame = 0;
  let enabled = false;
  let media: MediaQueryList | null = null;

  function collect(): void {
    const host = root.value;
    if (!host) return;
    items = Array.from(host.querySelectorAll<HTMLElement>("[data-parallax]")).map((el) => ({
      el,
      speed: Number.parseFloat(el.dataset.parallax ?? "0") || 0,
      fade: el.hasAttribute("data-parallax-fade"),
      section: (el.closest("section") as HTMLElement | null) ?? el,
    }));
  }

  function update(): void {
    frame = 0;
    const vh = window.innerHeight;
    for (const item of items) {
      const rect = item.section.getBoundingClientRect();
      if (rect.bottom < -40 || rect.top > vh + 40) continue;
      // 区块中线与视口中线的距离：首屏封面在页面顶端时为 0
      const distance = rect.top + rect.height / 2 - vh / 2;
      const shift = Math.max(-MAX_SHIFT, Math.min(MAX_SHIFT, -distance * item.speed));
      item.el.style.setProperty("--parallax-y", `${shift.toFixed(1)}px`);
      if (item.fade) {
        // 区块向上滚出时逐渐淡出：滚过自身一半高度时降到 0
        const progress = Math.max(0, -rect.top) / Math.max(1, rect.height * 0.55);
        item.el.style.setProperty("--parallax-fade", Math.max(0, 1 - progress).toFixed(3));
      }
    }
  }

  function schedule(): void {
    if (!frame) frame = window.requestAnimationFrame(update);
  }

  function reset(): void {
    for (const item of items) {
      item.el.style.removeProperty("--parallax-y");
      item.el.style.removeProperty("--parallax-fade");
    }
  }

  function enable(): void {
    if (enabled) return;
    enabled = true;
    collect();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    update();
  }

  function disable(): void {
    if (!enabled) return;
    enabled = false;
    window.removeEventListener("scroll", schedule);
    window.removeEventListener("resize", schedule);
    if (frame) window.cancelAnimationFrame(frame);
    frame = 0;
    reset();
  }

  function sync(): void {
    if (media?.matches) disable();
    else enable();
  }

  onMounted(() => {
    if (typeof window.matchMedia !== "function") return;
    media = window.matchMedia(DISABLE_QUERY);
    media.addEventListener("change", sync);
    sync();
  });

  onBeforeUnmount(() => {
    media?.removeEventListener("change", sync);
    disable();
  });
}
