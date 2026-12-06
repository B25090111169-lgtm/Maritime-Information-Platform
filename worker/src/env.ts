import type { Context } from "hono";

export type Env = {
  DB: D1Database;
  ASSETS: Fetcher;
  ENVIRONMENT: string;
  ADMIN_KEY?: string;
  RESEND_API_KEY?: string;
  MAIL_FROM?: string;
  AFDIAN_USER_ID?: string;
  AFDIAN_TOKEN?: string;
  AFDIAN_PLAN_DAYS?: string;
  /** 只在测试中覆盖爱发电开放接口地址。 */
  AFDIAN_API_BASE?: string;
};

export type AppEnv = { Bindings: Env };
export type Ctx = Context<AppEnv>;

export const isDev = (env: Env): boolean => env.ENVIRONMENT === "development";

/** 当前时间（毫秒）。开发环境允许用 X-Test-Now 头快进，方便测试过期逻辑。 */
export function nowMs(c: Ctx): number {
  if (isDev(c.env)) {
    const forced = Number(c.req.header("x-test-now"));
    if (Number.isFinite(forced) && forced > 0) return forced;
  }
  return Date.now();
}

export function apiError(c: Ctx, status: 400 | 401 | 403 | 404 | 409 | 429 | 500, code: string, message: string) {
  return c.json({ code, message }, status);
}

export const DAY_MS = 24 * 60 * 60 * 1000;
