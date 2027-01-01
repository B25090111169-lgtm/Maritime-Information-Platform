import { Hono } from "hono";
import { isDev, nowMs, type AppEnv, type Env } from "./env";
import { extendMembership, findOrCreateUser } from "./membership";
import { md5Hex, normalizeEmail } from "./security";

// 爱发电开放接口：https://guide.afdian.com/creator/developer
// sign = md5(token + "params" + params + "ts" + ts + "user_id" + user_id)
const DEFAULT_API_BASE = "https://afdian.com/api/open";

export function afdianSign(token: string, userId: string, params: string, ts: number): Promise<string> {
  return md5Hex(`${token}params${params}ts${ts}user_id${userId}`);
}

export interface AfdianOrder {
  out_trade_no: string;
  plan_id?: string;
  month?: number;
  total_amount?: string;
  remark?: string;
  status?: number;
}

/** 用开放接口按订单号复核，返回确认过的订单（status 2 = 成功）。 */
async function confirmOrder(env: Env, outTradeNo: string, nowSeconds: number): Promise<AfdianOrder | null> {
  if (!env.AFDIAN_USER_ID || !env.AFDIAN_TOKEN) return null;
  const params = JSON.stringify({ out_trade_no: outTradeNo });
  const sign = await afdianSign(env.AFDIAN_TOKEN, env.AFDIAN_USER_ID, params, nowSeconds);
  const base = (isDev(env) && env.AFDIAN_API_BASE) || DEFAULT_API_BASE;
  const response = await fetch(`${base}/query-order`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ user_id: env.AFDIAN_USER_ID, params, ts: nowSeconds, sign }),
  });
  if (!response.ok) return null;
  const data = (await response.json().catch(() => null)) as { ec?: number; data?: { list?: AfdianOrder[] } } | null;
  const order = data?.ec === 200 ? data.data?.list?.find((o) => o.out_trade_no === outTradeNo) : undefined;
  return order && order.status === 2 ? order : null;
}

const EMAIL_IN_TEXT = /[^\s@，,；;:：<>()（）]+@[^\s@，,；;:：<>()（）]+\.[A-Za-z]{2,}/;

export const afdian = new Hono<AppEnv>();

afdian.post("/webhook", async (c) => {
  const ok = () => c.json({ ec: 200, em: "" });
  const body = (await c.req.json().catch(() => null)) as { data?: { type?: string; order?: AfdianOrder } } | null;
  const pushed = body?.data?.type === "order" ? body.data.order : undefined;
  if (!pushed?.out_trade_no) return ok();
  const now = nowMs(c);
  const order = await confirmOrder(c.env, pushed.out_trade_no, Math.floor(now / 1000));
  if (!order) {
    console.warn("爱发电订单未通过复核", pushed.out_trade_no);
    return ok();
  }
  const email = normalizeEmail(order.remark?.match(EMAIL_IN_TEXT)?.[0] ?? null);
  const months = Math.max(1, Number(order.month) || 1);
  const inserted = await c.env.DB.prepare(
    `INSERT INTO orders (out_trade_no, email, plan_id, months, amount, remark, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(out_trade_no) DO NOTHING`,
  )
    .bind(order.out_trade_no, email, order.plan_id ?? null, months, order.total_amount ?? null, order.remark ?? null, now)
    .run();
  if (inserted.meta.changes === 0 || !email) return ok(); // 重复推送，或没留邮箱（等管理员手动开通）
  const days = months * (Number(c.env.AFDIAN_PLAN_DAYS) || 31);
  const user = await findOrCreateUser(c.env.DB, email, now);
  await extendMembership(c.env.DB, user.id, "member", days, `afdian:${order.out_trade_no}`, now);
  await c.env.DB.prepare("UPDATE orders SET applied = 1 WHERE out_trade_no = ?").bind(order.out_trade_no).run();
  return ok();
});
