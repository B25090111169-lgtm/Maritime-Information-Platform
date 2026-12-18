// 会员后端客户端：账号、会员状态、付费内容与管理员接口。
// 只有构建时设置 VITE_MEMBERSHIP=1（部署在带后端的 Cloudflare Worker 上）才启用；
// GitHub Pages 静态版没有后端，会员入口显示“即将开放”，不发任何请求。

export const MEMBERSHIP_ENABLED = import.meta.env.VITE_MEMBERSHIP === "1";
/** 爱发电会员页地址（开通会员按钮跳转）。 */
export const AFDIAN_URL: string = import.meta.env.VITE_AFDIAN_URL ?? "";

const API = "/api";

export interface Membership {
  active: boolean;
  plan: string | null;
  expiresAt: string | null;
}

export interface Me {
  email: string;
  membership: Membership;
}

export interface PaidIndexItem {
  slug: string;
  title: string;
}

export interface PaidContent {
  slug: string;
  title: string;
  bodyMd: string;
  updatedAt: string;
}

export type PaidResult =
  | { status: "ok"; content: PaidContent }
  | { status: "login" }
  | { status: "member" }
  | { status: "missing" };

export class MemberApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "MemberApiError";
    this.status = status;
    this.code = code;
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("accept", "application/json");
  if (init.body !== undefined) headers.set("content-type", "application/json");
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, { credentials: "same-origin", ...init, headers });
  } catch {
    throw new MemberApiError(0, "NETWORK", "网络连接失败，请检查网络后重试");
  }
  if (response.status === 204) return undefined as T;
  const data = (await response.json().catch(() => null)) as { code?: string; message?: string } | null;
  if (!response.ok) {
    throw new MemberApiError(response.status, data?.code ?? "UNEXPECTED", data?.message ?? "请求失败，请稍后再试");
  }
  return data as T;
}

const post = <T>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

export function requestCode(email: string): Promise<{ ok: true; devCode?: string }> {
  return post("/auth/request-code", { email });
}

export function verifyCode(email: string, code: string): Promise<{ email: string }> {
  return post("/auth/verify", { email, code });
}

export function logout(): Promise<void> {
  return post("/auth/logout", {});
}

/** 当前登录用户；未登录返回 null。 */
export async function fetchMe(): Promise<Me | null> {
  try {
    return await call<Me>("/me");
  } catch (error) {
    if (error instanceof MemberApiError && error.status === 401) return null;
    throw error;
  }
}

let paidIndex: Promise<PaidIndexItem[]> | null = null;

/** 哪些条目有会员深度内容（公开，只有标题）。同一页面会话只请求一次。 */
export function fetchPaidIndex(): Promise<PaidIndexItem[]> {
  if (!paidIndex) {
    paidIndex = call<{ items: PaidIndexItem[] }>("/paid-index").then((r) => r.items);
    paidIndex.catch(() => (paidIndex = null));
  }
  return paidIndex;
}

export function clearPaidIndexCache(): void {
  paidIndex = null;
}

export async function fetchPaid(slug: string): Promise<PaidResult> {
  try {
    return { status: "ok", content: await call<PaidContent>(`/paid/${encodeURIComponent(slug)}`) };
  } catch (error) {
    if (error instanceof MemberApiError) {
      if (error.status === 401) return { status: "login" };
      if (error.status === 403) return { status: "member" };
      if (error.status === 404) return { status: "missing" };
    }
    throw error;
  }
}

// ---------- 管理员 ----------

export interface AdminUser {
  email: string;
  createdAt: string;
  membership: Membership;
}

export interface AdminOrder {
  outTradeNo: string;
  email: string | null;
  planId: string | null;
  months: number;
  amount: string | null;
  remark: string | null;
  applied: number;
  createdAt: number;
}

export function adminCall<T>(key: string, path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("authorization", `Bearer ${key}`);
  return call<T>(`/admin${path}`, { ...init, headers });
}

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
