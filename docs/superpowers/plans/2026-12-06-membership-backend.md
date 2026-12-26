# 会员后端 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给网站加真正的后端：邮箱验证码登录、会员校验、付费内容只从服务器返回、管理员后台（管理员密钥）、爱发电订单自动开通。

**Architecture:** 新增 `worker/`（Cloudflare Worker + Hono + D1）。整站（Vite 构建产物）作为 Worker 的静态资源和 `/api/*` 同域部署，Cookie 无跨域问题。GitHub Pages 版继续可用，但没有后端时会员入口显示“即将开放”。付费内容只存 D1，由 /admin 上传；公开仓库和静态产物里没有付费内容。

**Tech Stack:** Cloudflare Workers、D1、Hono 4、wrangler 4；前端 Vue 3 + vue-router（现有）；测试：worker 用 vitest 3 + 本地 `wrangler dev`（真实本地 D1），前端用现有 vitest + Playwright。

**Spec:** `docs/superpowers/specs/2026-12-05-paid-membership-design.md`（第 5、6、7、7a 节）

## Global Constraints

- 任何密钥（ADMIN_KEY、RESEND_API_KEY、AFDIAN_TOKEN、Cloudflare Token）只放 Cloudflare Secrets / GitHub Secrets，不进代码、不进日志。
- 付费内容只存在 D1；公开仓库和 `frontend/dist` 里不得出现付费字段。
- 邮箱验证码：6 位数字，10 分钟过期，同一邮箱 60 秒内只能发 1 次、1 小时最多 5 次，每个验证码最多试 5 次。
- 会话：随机 32 字节 token，D1 只存 SHA-256；Cookie `sid`，HttpOnly、Secure、SameSite=Lax、Path=/、30 天。
- 写操作（POST/PUT/DELETE）要求 `Content-Type: application/json`，且 `Origin` 与请求 host 一致（防 CSRF）；管理员接口用 `Authorization: Bearer <ADMIN_KEY>`，常量时间比较。
- 本地开发（`ENVIRONMENT=development` 且未配 RESEND_API_KEY）验证码打印在 worker 日志并在响应里返回 `devCode`；生产环境绝不返回。
- 现有 14 个条目保持免费，不改它们的展示。
- 文案中文；不出现“非 AI / 不是 AI”字样；沿用现有视觉系统（深海蓝 + 电光蓝、直角、仅浅色、无渐变）。

## Review Focus

- 邮箱大小写/空格不同（`A@QQ.com ` vs `a@qq.com`）：应视为同一账号 → Task 2 测试 `normalizes email`。
- 会员过期后再访问付费接口：应返回 403 `MEMBERSHIP_REQUIRED`，不是 200 → Task 3 测试 `expired membership is rejected`。
- 管理员密钥未配置（ADMIN_KEY 为空）：所有管理员接口一律 401，不能被空 Bearer 通过 → Task 4 测试 `empty admin key never authorizes`。
- 爱发电重复推送同一订单：会员只延期一次 → Task 5 测试 `duplicate order is idempotent`。
- 静态站没有后端（GitHub Pages）：会员入口降级为“即将开放”，条目页不报错 → Task 6 单测 `membership disabled without api`。

---

### Task 1: Worker 骨架、D1 表、测试框架

**Files:**
- Create: `worker/package.json`、`worker/tsconfig.json`、`worker/wrangler.toml`、`worker/src/index.ts`、`worker/src/env.ts`、`worker/migrations/0001_init.sql`、`worker/test/setup.ts`、`worker/test/health.test.ts`、`worker/vitest.config.ts`、`worker/.dev.vars.example`

**Interfaces:**
- Produces: `type Env = { DB: D1Database; ASSETS: Fetcher; ENVIRONMENT: string; ADMIN_KEY?: string; RESEND_API_KEY?: string; MAIL_FROM?: string; AFDIAN_USER_ID?: string; AFDIAN_TOKEN?: string; AFDIAN_PLAN_DAYS?: string }`；`app: Hono<{Bindings: Env}>`；`GET /api/health → {ok:true}`。
- 表：`users(id, email UNIQUE, created_at)`、`login_codes(email, code_hash, expires_at, attempts, created_at)`、`sessions(token_hash PK, user_id, expires_at)`、`memberships(user_id PK, plan, expires_at, source, updated_at)`、`paid_content(slug PK, title, body_md, updated_at)`、`orders(out_trade_no PK, email, plan_id, months, amount, raw, created_at)`。
- 测试 helper：`api(path, init?) → Response`（指向 globalSetup 启动的 `wrangler dev --local`，端口 8788，每次运行前 `wrangler d1 migrations apply --local` 到临时 persist 目录）。

- [ ] Step 1: 写 `health.test.ts`：`GET /api/health` 返回 200 `{ok:true}`；未知 `/api/x` 返回 404 JSON `{code:"NOT_FOUND"}`。
- [ ] Step 2: 运行 `cd worker && npm test`，预期失败。
- [ ] Step 3: 实现骨架；非 `/api/*` 请求交给 `env.ASSETS.fetch`（wrangler `[assets] directory="../frontend/dist" not_found_handling="single-page-application" run_worker_first=["/api/*"]`）。
- [ ] Step 4: `npm test` 通过。
- [ ] Step 5: Commit。

### Task 2: 邮箱验证码登录与会话

**Files:** Create `worker/src/auth.ts`、`worker/src/mail.ts`、`worker/src/security.ts`、`worker/test/auth.test.ts`

**Interfaces:**
- `POST /api/auth/request-code {email}` → 200 `{ok:true, devCode?}`；400 `INVALID_EMAIL`；429 `TOO_MANY_REQUESTS`。
- `POST /api/auth/verify {email, code}` → 200 `{email}` + Set-Cookie `sid`；400 `INVALID_CODE`（错误/过期/超次数）。
- `POST /api/auth/logout` → 204，清 Cookie、删会话。
- `GET /api/me` → 200 `{email, membership:{active:boolean, plan:string|null, expiresAt:string|null}}`；401 `UNAUTHENTICATED`。
- `sendLoginCode(env, email, code): Promise<void>`（有 RESEND_API_KEY 时调 Resend `POST https://api.resend.com/emails`，否则仅开发环境打印）。
- `getSessionUser(c): Promise<{id:number,email:string}|null>`；`sha256Hex(s)`；`timingSafeEqual(a,b)`；`requireSameOrigin` 中间件。

- [ ] Step 1: 测试：`full login flow`（请求码→验证→/api/me 返回邮箱且 active=false）；`normalizes email`；`wrong code 5 times locks code`；`resend within 60s is 429`；`expired code rejected`（测试用 `X-Test-Now` 头仅在 development 生效来快进时间）；`logout clears session`；`cross-origin POST is 403`。
- [ ] Step 2: 运行，预期失败。
- [ ] Step 3: 实现。
- [ ] Step 4: 通过。
- [ ] Step 5: Commit。

### Task 3: 会员校验与付费内容接口

**Files:** Create `worker/src/membership.ts`、`worker/test/paid.test.ts`

**Interfaces:**
- `getMembership(db, userId, now): Promise<{active, plan, expiresAt}>`；`extendMembership(db, userId, plan, days, source, now)`（从 max(now, 当前到期日) 往后加）。
- `GET /api/paid/:slug` → 200 `{slug, title, bodyMd, updatedAt}`；401 `UNAUTHENTICATED`；403 `MEMBERSHIP_REQUIRED`；404 `NOT_FOUND`。
- `GET /api/paid-index` → 公开，返回有付费补充的 slug 与标题列表（不含正文），供前端决定是否显示锁定卡。

- [ ] Step 1: 测试：`non member gets 403`、`member gets content`、`expired membership is rejected`、`anonymous gets 401`、`paid-index has no body`。
- [ ] Step 2–5: 失败 → 实现 → 通过 → Commit。

### Task 4: 管理员接口

**Files:** Create `worker/src/admin.ts`、`worker/test/admin.test.ts`

**Interfaces:**
- 鉴权：`Authorization: Bearer <ADMIN_KEY>`；ADMIN_KEY 为空或长度 < 24 时一律 401。
- `GET /api/admin/users?q=` → `[{email, createdAt, membership}]`（最多 100 条）。
- `POST /api/admin/memberships {email, plan, days}` → 开通/延期（用户不存在则创建）；`DELETE /api/admin/memberships/:email` → 取消。
- `GET /api/admin/paid`、`PUT /api/admin/paid/:slug {title, bodyMd}`、`DELETE /api/admin/paid/:slug`。
- `GET /api/admin/orders` → 最近 100 个爱发电订单。

- [ ] Step 1: 测试：`wrong key 401`、`empty admin key never authorizes`、`grant then user sees active`、`put paid content then member reads it`、`revoke membership`。
- [ ] Step 2–5: 失败 → 实现 → 通过 → Commit。

### Task 5: 爱发电 Webhook 自动开通

**Files:** Create `worker/src/afdian.ts`、`worker/test/afdian.test.ts`

**Interfaces:**
- `POST /api/afdian/webhook`（不校验 Origin）→ 总是返回 `{"ec":200,"em":""}`。收到订单后用开放接口 `query-order` 按 `out_trade_no` 复核（签名按官方文档），复核通过才开通；订单 `remark` 里找邮箱，找到则按 `month × AFDIAN_PLAN_DAYS(默认 31)` 天延期，找不到邮箱则只记录订单，待管理员手动绑定。
- `afdianSign(token, userId, params, ts): string`。
- 测试中 `AFDIAN_API_BASE` 指向 worker 内置的 development-only 假接口 `/api/__test/afdian/query-order`。

- [ ] Step 1: 测试：`order with email in remark grants membership`、`duplicate order is idempotent`、`order without email is stored only`、`order not confirmed by api is ignored`、`sign matches known vector`。
- [ ] Step 2–5: 失败 → 实现 → 通过 → Commit。

### Task 6: 前端：登录、会员中心、付费墙

**Files:**
- Create: `frontend/src/api/member.ts`、`frontend/src/composables/session.ts`、`frontend/src/views/LoginView.vue`、`frontend/src/views/AccountView.vue`、`frontend/src/components/PaidSection.vue`、`frontend/src/styles/member.css`、`frontend/src/api/member.test.ts`
- Modify: `frontend/src/router/index.ts`（`/login/`、`/account/`、`/admin/`）、`frontend/src/components/SiteHeader.vue`（“登录”/“我的会员”）、`frontend/src/views/EntryView.vue`（文末插入 `<PaidSection :slug>`）、`frontend/vite.config.ts`（dev 代理 `/api` → 8787）、`frontend/src/main.ts`（引入 member.css）

**Interfaces:**
- `MEMBERSHIP_ENABLED = import.meta.env.VITE_MEMBERSHIP === "1"`；`useSession(): {user: Ref<Me|null>, loading, refresh(), logout()}`。
- `PaidSection`：条目在 paid-index 中才显示；非会员显示锁定卡（标题 + “开通会员解锁”按钮 → /account/）；会员显示 markdown 正文（沿用 `composables/markdown.ts` + DOMPurify）。
- `AccountView`：未登录跳 /login/?next=；显示到期时间、开通说明（爱发电链接 `VITE_AFDIAN_URL`，提示“付款留言填写本站登录邮箱”）、退出登录。

- [ ] Step 1: 单测：`membership disabled without api`（`VITE_MEMBERSHIP` 未设时 header 不显示登录、PaidSection 不渲染）；`member.ts` 对 401/403 返回对应状态。
- [ ] Step 2–5: 失败 → 实现 → `npm run typecheck && npm run lint && npm test` 通过 → Commit。

### Task 7: 管理员后台页面

**Files:** Create `frontend/src/views/AdminView.vue`；Modify router

- 密钥输入后存 `sessionStorage`（关闭标签即失效），不写 localStorage；三栏：用户与会员（搜索、开通 N 天、取消）、付费内容（列表、编辑标题与 markdown、删除）、爱发电订单。
- [ ] Step 1–4: 实现 → 本地 wrangler dev + vite 构建产物端到端手测并截图 → Commit。

### Task 8: 部署工作流与说明

**Files:** Create `.github/workflows/worker.yml`、`worker/README.md`；Modify `README.md`

- 工作流：push 到 main 且仓库有 `CLOUDFLARE_API_TOKEN` secret 时，`VITE_BASE=/ VITE_MEMBERSHIP=1` 构建前端 → 用仓库变量 `D1_DATABASE_ID` 替换 wrangler.toml 占位 → `wrangler d1 migrations apply DB --remote` → `wrangler deploy`。没有 secret 时跳过并在日志说明。
- README：用户需做的步骤（Cloudflare 账号、建 D1、填变量与 secrets、设 ADMIN_KEY / RESEND_API_KEY / MAIL_FROM / AFDIAN_*、绑定域名、爱发电 Webhook 地址 `https://<域名>/api/afdian/webhook`）。
- [ ] Step 1: `npx wrangler deploy --dry-run` 通过；actionlint（若可用）。
- [ ] Step 2: Commit。
