import { Hono } from "hono";
import { apiError, nowMs, type AppEnv } from "./env";
import { extendMembership, findOrCreateUser, getMembership, revokeMembership } from "./membership";
import { normalizeEmail, timingSafeEqual } from "./security";

const MIN_KEY_LENGTH = 24;
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,99}$/;

export const admin = new Hono<AppEnv>();

admin.use("*", async (c, next) => {
  const key = c.env.ADMIN_KEY ?? "";
  const header = c.req.header("authorization") ?? "";
  const given = header.startsWith("Bearer ") ? header.slice(7) : "";
  if (key.length < MIN_KEY_LENGTH || !given || !(await timingSafeEqual(given, key))) {
    return apiError(c, 401, "ADMIN_UNAUTHORIZED", "管理员密钥不正确");
  }
  await next();
});

admin.get("/users", async (c) => {
  const q = (c.req.query("q") ?? "").trim().toLowerCase();
  const { results } = await c.env.DB.prepare(
    "SELECT id, email, created_at FROM users WHERE email LIKE ? ORDER BY id DESC LIMIT 100",
  )
    .bind(`%${q.replace(/[%_]/g, "")}%`)
    .all<{ id: number; email: string; created_at: string }>();
  const now = nowMs(c);
  const users = await Promise.all(
    results.map(async (u) => ({ email: u.email, createdAt: u.created_at, membership: await getMembership(c.env.DB, u.id, now) })),
  );
  return c.json({ users });
});

admin.post("/memberships", async (c) => {
  const body = (await c.req.json().catch(() => ({}))) as { email?: unknown; plan?: unknown; days?: unknown };
  const email = normalizeEmail(body.email);
  const days = Number(body.days);
  const plan = typeof body.plan === "string" && body.plan.trim() ? body.plan.trim().slice(0, 40) : "member";
  if (!email) return apiError(c, 400, "INVALID_EMAIL", "邮箱格式不正确");
  if (!Number.isInteger(days) || days < 1 || days > 3660) return apiError(c, 400, "INVALID_DAYS", "天数需在 1 到 3660 之间");
  const now = nowMs(c);
  const user = await findOrCreateUser(c.env.DB, email, now);
  await extendMembership(c.env.DB, user.id, plan, days, "admin", now);
  return c.json({ email, membership: await getMembership(c.env.DB, user.id, now) });
});

admin.delete("/memberships/:email", async (c) => {
  const email = normalizeEmail(decodeURIComponent(c.req.param("email")));
  if (!email) return apiError(c, 400, "INVALID_EMAIL", "邮箱格式不正确");
  const user = await c.env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first<{ id: number }>();
  if (!user) return apiError(c, 404, "NOT_FOUND", "用户不存在");
  await revokeMembership(c.env.DB, user.id);
  return c.body(null, 204);
});

admin.get("/paid", async (c) => {
  const { results } = await c.env.DB.prepare(
    "SELECT slug, title, body_md AS bodyMd, updated_at AS updatedAt FROM paid_content ORDER BY slug",
  ).all();
  return c.json({ items: results });
});

admin.put("/paid/:slug", async (c) => {
  const slug = c.req.param("slug");
  if (!SLUG_RE.test(slug)) return apiError(c, 400, "INVALID_SLUG", "条目标识只能用小写字母、数字和连字符");
  const body = (await c.req.json().catch(() => ({}))) as { title?: unknown; bodyMd?: unknown };
  const title = typeof body.title === "string" ? body.title.trim() : "";
  const bodyMd = typeof body.bodyMd === "string" ? body.bodyMd : "";
  if (!title || title.length > 200) return apiError(c, 400, "INVALID_TITLE", "标题不能为空，且不超过 200 字");
  if (!bodyMd.trim() || bodyMd.length > 200_000) return apiError(c, 400, "INVALID_BODY", "正文不能为空，且不超过 20 万字");
  await c.env.DB.prepare(
    `INSERT INTO paid_content (slug, title, body_md, updated_at) VALUES (?, ?, ?, ?)
     ON CONFLICT(slug) DO UPDATE SET title = excluded.title, body_md = excluded.body_md, updated_at = excluded.updated_at`,
  )
    .bind(slug, title, bodyMd, nowMs(c))
    .run();
  return c.json({ slug, title });
});

admin.delete("/paid/:slug", async (c) => {
  await c.env.DB.prepare("DELETE FROM paid_content WHERE slug = ?").bind(c.req.param("slug")).run();
  return c.body(null, 204);
});

admin.get("/orders", async (c) => {
  const { results } = await c.env.DB.prepare(
    `SELECT out_trade_no AS outTradeNo, email, plan_id AS planId, months, amount, remark, applied, created_at AS createdAt
     FROM orders ORDER BY created_at DESC LIMIT 100`,
  ).all();
  return c.json({ orders: results });
});
