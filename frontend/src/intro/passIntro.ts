// 开场动效：一张深蓝 INTERCONTINENTAL PASS 通行证沿锯齿撕线从中间撕成上下两半，露出首页。
//
// 规则：
// - 只在首页、每个浏览器会话播放一次（sessionStorage 记录）；
// - 系统开启“减弱动效”、浏览器自动化（navigator.webdriver）、sessionStorage 不可用时不播放；
// - 全程不超过 1.2 秒，点击 / 触摸 / 任意键立即跳过；
// - 窄屏（< 48rem）用简化版：齿数减半、不旋转、无剪刀与阴影，总长约 0.75 秒；
// - 遮罩由 JS 插入，没有 JS 时页面内容照常显示；不阻塞 Vue 挂载与数据加载，撕开过程中遮罩不拦截点击；
// - 地址带 ?intro=1 时强制播放（用于演示和端到端测试）。
// 文字只用品牌英文，避免与多语言切换冲突。

export const INTRO_STORAGE_KEY = "ip-pass-intro-seen";

const NARROW_QUERY = "(max-width: 47.99rem)";
const REDUCED_QUERY = "(prefers-reduced-motion: reduce)";

export interface IntroEnv {
  pathname: string;
  search: string;
  base: string;
  reducedMotion: boolean;
  webdriver: boolean;
  storage: Pick<Storage, "getItem" | "setItem"> | null;
}

function isHomePath(pathname: string, base: string): boolean {
  const root = base.endsWith("/") ? base : `${base}/`;
  return pathname === root || pathname === root.slice(0, -1) || pathname === `${root}index.html`;
}

/** 是否应播放开场；决定播放时顺带写入会话标记，刷新不会重播。 */
export function shouldPlayIntro(env: IntroEnv): boolean {
  const forced = new URLSearchParams(env.search).get("intro");
  if (forced === "0") return false;
  if (env.reducedMotion) return false;
  if (forced === "1") return true;
  if (env.webdriver) return false;
  if (!isHomePath(env.pathname, env.base)) return false;
  if (!env.storage) return false;
  try {
    if (env.storage.getItem(INTRO_STORAGE_KEY)) return false;
    env.storage.setItem(INTRO_STORAGE_KEY, "1");
    return true;
  } catch {
    return false;
  }
}

/** 锯齿撕线的折点（x 为百分比，y 为 -1 / +1 表示偏上 / 偏下一个齿高）。 */
export function tearPoints(teeth: number): { x: number; y: -1 | 1 }[] {
  const points: { x: number; y: -1 | 1 }[] = [];
  const segments = teeth * 2;
  for (let i = 0; i <= segments; i += 1) {
    points.push({ x: Math.round((i / segments) * 10000) / 100, y: i % 2 === 0 ? -1 : 1 });
  }
  return points;
}

function clipPolygon(teeth: number, tooth: number, half: "top" | "bottom"): string {
  const zig = tearPoints(teeth).map((p) => `${p.x}% calc(50% ${p.y < 0 ? "-" : "+"} ${tooth}px)`);
  if (half === "top") return `polygon(0 0, 100% 0, ${zig.reverse().join(", ")})`;
  return `polygon(${zig.join(", ")}, 100% 100%, 0 100%)`;
}

function perforationSvg(teeth: number): string {
  const pts = tearPoints(teeth)
    .map((p) => `${(p.x * 10).toFixed(1)},${p.y < 0 ? 0 : 14}`)
    .join(" ");
  return (
    `<svg class="pass-intro__perf" viewBox="0 0 1000 14" preserveAspectRatio="none" aria-hidden="true">` +
    `<polyline points="${pts}" pathLength="100" vector-effect="non-scaling-stroke"/></svg>`
  );
}

const CARD = `
  <div class="pass-intro__card">
    <div class="pass-intro__mosaic"></div>
    <div class="pass-intro__row pass-intro__row--top">
      <span>INTERCONTINENTAL PASS</span><span>Nº 0001 · CLEARANCE</span>
    </div>
    <p class="pass-intro__title"><span>INTERCONTINENTAL</span><span>PASS</span></p>
    <div class="pass-intro__stamp"><span>✓ CLEARED</span></div>
    <div class="pass-intro__row pass-intro__row--bottom">
      <span>AFRICA · BUILDING MATERIALS</span><span>CONTINENTPASS.COM</span>
    </div>
  </div>`;

/** 插入遮罩并播放；返回清理函数。 */
export function mountPassIntro(doc: Document = document): () => void {
  const win = doc.defaultView ?? window;
  const narrow = win.matchMedia(NARROW_QUERY).matches;
  const teeth = narrow ? 14 : 30;
  const tooth = narrow ? 5 : 7;

  const root = doc.createElement("div");
  root.className = `pass-intro${narrow ? " pass-intro--lite" : ""}`;
  root.setAttribute("aria-hidden", "true");
  root.innerHTML =
    `<div class="pass-intro__half pass-intro__half--top"><div class="pass-intro__clip" style="clip-path:${clipPolygon(teeth, tooth, "top")}">${CARD}</div></div>` +
    `<div class="pass-intro__half pass-intro__half--bottom"><div class="pass-intro__clip" style="clip-path:${clipPolygon(teeth, tooth, "bottom")}">${CARD}</div></div>` +
    perforationSvg(teeth) +
    (narrow ? "" : `<span class="pass-intro__scissors">✂</span>`) +
    `<span class="pass-intro__hint">TAP TO SKIP</span>`;

  let done = false;
  let removeTimer = 0;
  const cleanup = (): void => {
    if (done) return;
    done = true;
    win.clearTimeout(removeTimer);
    root.removeEventListener("pointerdown", skip);
    win.removeEventListener("keydown", skip);
    root.remove();
  };
  function skip(): void {
    if (done) return;
    root.classList.add("is-skipped");
    win.clearTimeout(removeTimer);
    removeTimer = win.setTimeout(cleanup, 180);
  }

  root.addEventListener("pointerdown", skip);
  win.addEventListener("keydown", skip);
  root.addEventListener("animationend", (e) => {
    if ((e.target as Element).classList.contains("pass-intro__half--bottom")) cleanup();
  });
  // 兜底：动画事件丢失（后台标签页等）时也会移除
  removeTimer = win.setTimeout(cleanup, narrow ? 1000 : 1400);

  (doc.body ?? doc.documentElement).appendChild(root);
  // 提前请求 Anton 字形，加载前用 Impact 等后备字体
  doc.fonts?.load?.("400 1em Anton").catch(() => undefined);
  return cleanup;
}

/** 入口：判断并播放。 */
export function startPassIntro(): void {
  if (typeof window === "undefined") return;
  let storage: Storage | null = null;
  try {
    storage = window.sessionStorage;
  } catch {
    storage = null;
  }
  const play = shouldPlayIntro({
    pathname: window.location.pathname,
    search: window.location.search,
    base: import.meta.env.BASE_URL || "/",
    reducedMotion: window.matchMedia(REDUCED_QUERY).matches,
    webdriver: Boolean(navigator.webdriver),
    storage,
  });
  if (play) mountPassIntro();
}
