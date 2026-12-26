import { DAY_MS } from "./env";

export interface MembershipView {
  active: boolean;
  plan: string | null;
  expiresAt: string | null;
}

export async function getMembership(db: D1Database, userId: number, now: number): Promise<MembershipView> {
  const row = await db
    .prepare("SELECT plan, expires_at FROM memberships WHERE user_id = ?")
    .bind(userId)
    .first<{ plan: string; expires_at: number }>();
  if (!row) return { active: false, plan: null, expiresAt: null };
  return { active: row.expires_at > now, plan: row.plan, expiresAt: new Date(row.expires_at).toISOString() };
}

/** 从 max(现在, 当前到期日) 起往后延 days 天。 */
export async function extendMembership(
  db: D1Database,
  userId: number,
  plan: string,
  days: number,
  source: string,
  now: number,
): Promise<void> {
  const row = await db
    .prepare("SELECT expires_at FROM memberships WHERE user_id = ?")
    .bind(userId)
    .first<{ expires_at: number }>();
  const base = Math.max(now, row?.expires_at ?? 0);
  const expiresAt = base + days * DAY_MS;
  await db
    .prepare(
      `INSERT INTO memberships (user_id, plan, expires_at, source, updated_at) VALUES (?, ?, ?, ?, ?)
       ON CONFLICT(user_id) DO UPDATE SET plan = excluded.plan, expires_at = excluded.expires_at,
       source = excluded.source, updated_at = excluded.updated_at`,
    )
    .bind(userId, plan, expiresAt, source, now)
    .run();
}

export async function revokeMembership(db: D1Database, userId: number): Promise<void> {
  await db.prepare("DELETE FROM memberships WHERE user_id = ?").bind(userId).run();
}

export async function findOrCreateUser(db: D1Database, email: string, now: number): Promise<{ id: number; email: string }> {
  await db
    .prepare("INSERT INTO users (email, created_at) VALUES (?, ?) ON CONFLICT(email) DO NOTHING")
    .bind(email, new Date(now).toISOString())
    .run();
  const user = await db.prepare("SELECT id, email FROM users WHERE email = ?").bind(email).first<{ id: number; email: string }>();
  if (!user) throw new Error("user upsert failed");
  return user;
}
