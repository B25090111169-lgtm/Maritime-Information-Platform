import { Hono } from "hono";
import { deleteCookie, getCookie, setCookie } from "hono/cookie";
import { apiError, DAY_MS, isDev, nowMs, type AppEnv, type Ctx } from "./env";
import { MailError, sendLoginCode } from "./mail";
import { findOrCreateUser, getMembership } from "./membership";
import { normalizeEmail, randomDigits, randomToken, sha256Hex } from "./security";

const CODE_TTL_MS = 10 * 60 * 1000;
const RESEND_GAP_MS = 60 * 1000;
const MAX_CODES_PER_HOUR = 5;
const MAX_ATTEMPTS = 5;
const SESSION_DAYS = 30;
const COOKIE = "sid";

export async function getSessionUser(c: Ctx): Promise<{ id: number; email: string } | null> {
  const token = getCookie(c, COOKIE);
  if (!token) return null;
  const row = await c.env.DB.prepare(
    `SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id
     WHERE s.token_hash = ? AND s.expires_at > ?`,
  )
    .bind(await sha256Hex(token), nowMs(c))
    .first<{ id: number; email: string }>();
  return row ?? null;
}

export const auth = new Hono<AppEnv>();

auth.post("/request-code", async (c) => {
  const body = await c.req.json().catch(() => ({}));
  const email = normalizeEmail((body as { email?: unknown }).email);
  if (!email) return apiError(c, 400, "INVALID_EMAIL", "请填写正确的邮箱地址");
  const now = nowMs(c);
  const recent = await c.env.DB.prepare(
    "SELECT COUNT(*) AS n, MAX(created_at) AS last FROM login_codes WHERE email = ? AND created_at > ?",
  )
    .bind(email, now - 60 * 60 * 1000)
    .first<{ n: number; last: number | null }>();
  if (recent && recent.last && now - recent.last < RESEND_GAP_MS) {
    return apiError(c, 429, "TOO_MANY_REQUESTS", "发送太频繁，请 1 分钟后再试");
  }
  if (recent && recent.n >= MAX_CODES_PER_HOUR) {
    return apiError(c, 429, "TOO_MANY_REQUESTS", "这个邮箱 1 小时内发送次数已达上限，请稍后再试");
  }
  const code = randomDigits(6);
  try {
    await sendLoginCode(c.env, email, code);
  } catch (error) {
    if (error instanceof MailError) return apiError(c, 500, "MAIL_FAILED", "验证码发送失败，请稍后再试");
    throw error;
  }
  // 新验证码生效后，旧的作废
  await c.env.DB.batch([
    c.env.DB.prepare("UPDATE login_codes SET used = 1 WHERE email = ? AND used = 0").bind(email),
    c.env.DB.prepare("INSERT INTO login_codes (email, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?)").bind(
      email,
      await sha256Hex(`${email}:${code}`),
      now + CODE_TTL_MS,
      now,
    ),
  ]);
  const devCode = isDev(c.env) && !c.env.RESEND_API_KEY ? code : undefined;
  return c.json({ ok: true, ...(devCode ? { devCode } : {}) });
});

auth.post("/verify", async (c) => {
  const body = (await c.req.json().catch(() => ({}))) as { email?: unknown; code?: unknown };
  const email = normalizeEmail(body.email);
  const code = typeof body.code === "string" ? body.code.trim() : "";
  const invalid = () => apiError(c, 400, "INVALID_CODE", "验证码不正确或已过期，请重新获取");
  if (!email || !/^\d{6}$/.test(code)) return invalid();
  const now = nowMs(c);
  const row = await c.env.DB.prepare(
    "SELECT id, code_hash, expires_at, attempts FROM login_codes WHERE email = ? AND used = 0 ORDER BY id DESC LIMIT 1",
  )
    .bind(email)
    .first<{ id: number; code_hash: string; expires_at: number; attempts: number }>();
  if (!row || row.expires_at <= now || row.attempts >= MAX_ATTEMPTS) return invalid();
  if (row.code_hash !== (await sha256Hex(`${email}:${code}`))) {
    await c.env.DB.prepare("UPDATE login_codes SET attempts = attempts + 1 WHERE id = ?").bind(row.id).run();
    return invalid();
  }
  await c.env.DB.prepare("UPDATE login_codes SET used = 1 WHERE id = ?").bind(row.id).run();
  const user = await findOrCreateUser(c.env.DB, email, now);
  const token = randomToken();
  await c.env.DB.prepare("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)")
    .bind(await sha256Hex(token), user.id, now + SESSION_DAYS * DAY_MS)
    .run();
  setCookie(c, COOKIE, token, {
    httpOnly: true,
    secure: true,
    sameSite: "Lax",
    path: "/",
    maxAge: SESSION_DAYS * 24 * 60 * 60,
  });
  return c.json({ email: user.email });
});

auth.post("/logout", async (c) => {
  const token = getCookie(c, COOKIE);
  if (token) {
    await c.env.DB.prepare("DELETE FROM sessions WHERE token_hash = ?").bind(await sha256Hex(token)).run();
  }
  deleteCookie(c, COOKIE, { path: "/", secure: true });
  return c.body(null, 204);
});

export async function meHandler(c: Ctx) {
  const user = await getSessionUser(c);
  if (!user) return apiError(c, 401, "UNAUTHENTICATED", "请先登录");
  return c.json({ email: user.email, membership: await getMembership(c.env.DB, user.id, nowMs(c)) });
}
