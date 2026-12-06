import type { MiddlewareHandler } from "hono";
import { apiError, type AppEnv } from "./env";

const encoder = new TextEncoder();

export async function sha256Hex(input: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(input));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function md5Hex(input: string): Promise<string> {
  const digest = await crypto.subtle.digest("MD5", encoder.encode(input));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** 常量时间比较（先比哈希，长度不同也不提前返回）。 */
export async function timingSafeEqual(a: string, b: string): Promise<boolean> {
  const [ha, hb] = await Promise.all([sha256Hex(a), sha256Hex(b)]);
  let diff = a.length === b.length ? 0 : 1;
  for (let i = 0; i < ha.length; i++) diff |= ha.charCodeAt(i) ^ hb.charCodeAt(i);
  return diff === 0;
}

export function randomToken(bytes = 32): string {
  const buf = crypto.getRandomValues(new Uint8Array(bytes));
  return btoa(String.fromCharCode(...buf)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomDigits(length = 6): string {
  const buf = crypto.getRandomValues(new Uint32Array(length));
  return [...buf].map((n) => String(n % 10)).join("");
}

/** 写操作必须是 JSON 且同源，防止跨站提交。 */
export const requireSameOrigin: MiddlewareHandler<AppEnv> = async (c, next) => {
  if (["POST", "PUT", "DELETE", "PATCH"].includes(c.req.method)) {
    const type = c.req.header("content-type") ?? "";
    if (c.req.method !== "DELETE" && !type.toLowerCase().startsWith("application/json")) {
      return apiError(c, 400, "JSON_REQUIRED", "请求格式不正确");
    }
    const origin = c.req.header("origin");
    const host = new URL(c.req.url).host;
    if (!origin || new URL(origin).host !== host) {
      return apiError(c, 403, "BAD_ORIGIN", "请求来源不被允许");
    }
  }
  await next();
};

export function normalizeEmail(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const email = raw.trim().toLowerCase();
  if (email.length > 254) return null;
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? email : null;
}
