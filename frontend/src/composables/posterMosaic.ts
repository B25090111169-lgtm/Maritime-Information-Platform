// 首页封面像素格纹：按 INTERCONTINENTAL PASS 海报原稿复刻。
// 原稿参数（1920×1080）：18px 网格，13.7px 白色方块（偏移 2.2px），不透明度 0.015–0.19；
// 标题区域（椭圆）内逐渐变淡，底部 30% 渐隐到白；约 35% 的方块带核查勾（描边不透明度为方块的 1.2 倍）。

export const MOSAIC_PITCH = 18;
const SQUARE = 13.7;
const OFFSET = 2.2;
const MAX_ALPHA = 0.19;
const MIN_ALPHA = 0.015;
const CHECK_RATIO = 0.35;

/** 确定性伪随机数，保证每次绘制图案一致、窗口缩放时不闪烁。 */
function createRandom(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

/** 计算某个格子的方块不透明度（0 表示不画）。 */
export function cellAlpha(cx: number, cy: number, width: number, height: number, u: number): number {
  // 标题光晕椭圆：中心 (50%, 42.6%)，半轴 (36.5%w, 30.6%h)
  const dx = (cx - width * 0.5) / (width * 0.365);
  const dy = (cy - height * 0.426) / (height * 0.306);
  const d = Math.min(1, Math.hypot(dx, dy));
  const amplitude = MAX_ALPHA * Math.min(1, 0.1 + 0.9 * d ** 1.2);
  // 底部 30% 渐隐
  const t = cy / height;
  const fade = t > 0.7 ? 1 - 0.85 * ((t - 0.7) / 0.3) ** 1.2 : 1;
  const alpha = amplitude * fade * (0.25 + 0.75 * u);
  return alpha < MIN_ALPHA ? 0 : alpha;
}

export function drawPosterMosaic(ctx: CanvasRenderingContext2D, width: number, height: number): void {
  ctx.clearRect(0, 0, width, height);
  const random = createRandom(20261207);
  const cols = Math.ceil(width / MOSAIC_PITCH);
  const rows = Math.ceil(height / MOSAIC_PITCH);
  ctx.lineWidth = 1.3;
  ctx.lineJoin = "miter";

  for (let row = 0; row < rows; row += 1) {
    for (let col = 0; col < cols; col += 1) {
      const u = random();
      const hasCheck = random() < CHECK_RATIO;
      const x = col * MOSAIC_PITCH + OFFSET;
      const y = row * MOSAIC_PITCH + OFFSET;
      const alpha = cellAlpha(x + SQUARE / 2, y + SQUARE / 2, width, height, u);
      if (alpha === 0) continue;

      ctx.fillStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
      ctx.fillRect(x, y, SQUARE, SQUARE);

      if (hasCheck) {
        ctx.strokeStyle = `rgba(255, 255, 255, ${Math.min(1, alpha * 1.2).toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(x + 3.8, y + 7.3);
        ctx.lineTo(x + 6.3, y + 9.6);
        ctx.lineTo(x + 10.3, y + 4.3);
        ctx.stroke();
      }
    }
  }
}
