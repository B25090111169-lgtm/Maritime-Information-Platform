import { Hono } from "hono";
import { getSessionUser } from "./auth";
import { apiError, nowMs, type AppEnv } from "./env";
import { getMembership } from "./membership";

export const paid = new Hono<AppEnv>();

/** 公开：哪些条目有会员深度内容（只有标题，不含正文）。 */
paid.get("/paid-index", async (c) => {
  const { results } = await c.env.DB.prepare("SELECT slug, title FROM paid_content ORDER BY slug").all<{
    slug: string;
    title: string;
  }>();
  c.header("cache-control", "public, max-age=60");
  return c.json({ items: results });
});

paid.get("/paid/:slug", async (c) => {
  const user = await getSessionUser(c);
  if (!user) return apiError(c, 401, "UNAUTHENTICATED", "请先登录");
  const membership = await getMembership(c.env.DB, user.id, nowMs(c));
  if (!membership.active) return apiError(c, 403, "MEMBERSHIP_REQUIRED", "开通会员后可阅读");
  const row = await c.env.DB.prepare("SELECT slug, title, body_md, updated_at FROM paid_content WHERE slug = ?")
    .bind(c.req.param("slug"))
    .first<{ slug: string; title: string; body_md: string; updated_at: number }>();
  if (!row) return apiError(c, 404, "NOT_FOUND", "内容不存在");
  c.header("cache-control", "private, no-store");
  return c.json({ slug: row.slug, title: row.title, bodyMd: row.body_md, updatedAt: new Date(row.updated_at).toISOString() });
});
