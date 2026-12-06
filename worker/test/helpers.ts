export const BASE = "http://localhost:8788";
export const ADMIN_KEY = "test-admin-key-0123456789abcdef";

export interface CallOptions {
  method?: string;
  body?: unknown;
  cookie?: string;
  headers?: Record<string, string>;
  now?: number;
}

export function api(path: string, opts: CallOptions = {}): Promise<Response> {
  const headers: Record<string, string> = { origin: BASE, ...opts.headers };
  if (opts.body !== undefined) headers["content-type"] = "application/json";
  if (opts.cookie) headers.cookie = opts.cookie;
  if (opts.now) headers["x-test-now"] = String(opts.now);
  return fetch(`${BASE}${path}`, {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
}

let counter = 0;
export function uniqueEmail(): string {
  counter += 1;
  return `user${Date.now()}${counter}@qq.com`;
}

/** 完整登录，返回 Cookie 头。 */
export async function login(email: string, now?: number): Promise<string> {
  const r1 = await api("/api/auth/request-code", { body: { email }, now });
  const { devCode } = (await r1.json()) as { devCode: string };
  const r2 = await api("/api/auth/verify", { body: { email, code: devCode }, now });
  if (r2.status !== 200) throw new Error(`login failed ${r2.status}`);
  const setCookie = r2.headers.get("set-cookie") ?? "";
  return setCookie.split(";")[0]!;
}

export function admin(path: string, opts: CallOptions = {}): Promise<Response> {
  return api(`/api/admin${path}`, { ...opts, headers: { authorization: `Bearer ${ADMIN_KEY}`, ...opts.headers } });
}
