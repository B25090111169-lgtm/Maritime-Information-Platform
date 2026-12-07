// 首页背景视频：静音、循环、playsinline，进入视口才下载并播放，离开视口暂停。
// 以下情况只显示海报帧（不下载视频）：系统设置减弱动效、浏览器开启省流量（Save-Data）、
// 网络为 2G。窄屏（< 48rem）加载 768 宽的小文件。自动播放被拒时同样停在海报帧。
import { onBeforeUnmount, onMounted, type Ref } from "vue";

interface Sources {
  small: string;
  large: string;
}

interface NetworkInfo {
  saveData?: boolean;
  effectiveType?: string;
}

function shouldSkipVideo(): boolean {
  if (typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return true;
  }
  const connection = (navigator as Navigator & { connection?: NetworkInfo }).connection;
  if (connection?.saveData) return true;
  return connection?.effectiveType === "slow-2g" || connection?.effectiveType === "2g";
}

export function useBackgroundVideo(video: Ref<HTMLVideoElement | null>, sources: Sources): void {
  let observer: IntersectionObserver | null = null;
  let motionQuery: MediaQueryList | null = null;
  let loaded = false;

  function play(el: HTMLVideoElement): void {
    if (!loaded) {
      const small = window.matchMedia("(max-width: 47.99rem)").matches;
      el.src = small ? sources.small : sources.large;
      loaded = true;
    }
    const attempt = el.play();
    if (attempt) {
      attempt
        .then(() => el.classList.add("is-playing"))
        .catch(() => el.classList.remove("is-playing"));
    }
  }

  function stopForReducedMotion(): void {
    const el = video.value;
    if (!el || !motionQuery?.matches) return;
    el.pause();
    el.classList.remove("is-playing");
    observer?.disconnect();
    observer = null;
  }

  onMounted(() => {
    const el = video.value;
    if (!el || shouldSkipVideo()) return;
    // 某些浏览器只认属性不认 v-bind，播放前再确认一次静音
    el.muted = true;
    el.defaultMuted = true;
    if (typeof IntersectionObserver === "undefined") {
      play(el);
      return;
    }
    observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) play(el);
          else if (loaded) el.pause();
        }
      },
      { rootMargin: "200px 0px" },
    );
    observer.observe(el);
    motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    motionQuery.addEventListener("change", stopForReducedMotion);
  });

  onBeforeUnmount(() => {
    observer?.disconnect();
    observer = null;
    motionQuery?.removeEventListener("change", stopForReducedMotion);
    video.value?.pause();
  });
}
