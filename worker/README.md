# 会员后端（Cloudflare Worker + D1）

整站（前端构建产物）和 `/api/*` 部署在同一个 Worker、同一个域名下。付费内容只存在 D1 数据库里，由 `/admin/` 后台上传，不进仓库、不进静态文件。GitHub Pages 版继续可用，但没有后端，会员入口显示“即将开放”。

## 接口一览

| 接口 | 说明 |
|---|---|
| `POST /api/auth/request-code` `{email}` | 发 6 位验证码（10 分钟有效；同邮箱 60 秒 1 次、1 小时最多 5 次） |
| `POST /api/auth/verify` `{email, code}` | 验证并登录，写 HttpOnly Cookie（30 天） |
| `POST /api/auth/logout` | 退出 |
| `GET /api/me` | 当前用户与会员状态 |
| `GET /api/paid-index` | 哪些条目有会员内容（只有标题） |
| `GET /api/paid/:slug` | 会员内容正文（未登录 401，非会员 403） |
| `/api/admin/*` | 管理员接口，`Authorization: Bearer <ADMIN_KEY>` |
| `POST /api/afdian/webhook` | 爱发电订单回调；用开放接口复核后，按付款留言里的邮箱自动开通 |

## 本地开发

```bash
cd worker
npm ci
cp .dev.vars.example .dev.vars        # 本地密钥，不会提交
npm run migrate:local                 # 建本地 D1 表
npm run dev                           # http://localhost:8787（需要先构建 ../frontend/dist）
npm test                              # 31 个接口测试，自动启动临时本地 Worker
```

前端开发：`cd frontend && VITE_MEMBERSHIP=1 npm run dev`，`/api` 会代理到 8787。本地没配发信服务时，验证码直接显示在登录页和 Worker 日志里（只限开发环境）。

## 上线步骤（只需做一次）

1. **Cloudflare 账号**：注册 https://dash.cloudflare.com ，把你的域名接入 Cloudflare（改 NS）。
2. **建数据库**：后台 → Storage & Databases → D1 → Create，名字填 `africa-membership`，复制 Database ID。
3. **API Token**：右上角头像 → My Profile → API Tokens → Create Token → 用 “Edit Cloudflare Workers” 模板，并给 D1 加 Edit 权限。复制 Token 和 Account ID。
4. **GitHub 仓库设置**（Settings → Secrets and variables → Actions）：
   - Secrets：`CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`
   - Variables：`D1_DATABASE_ID`（第 2 步复制的 ID），`AFDIAN_URL`（爱发电会员页地址，可后补）
5. 推到 main 或手动运行 “Deploy membership site to Cloudflare” 工作流，会自动建表并部署。
6. **Cloudflare 后台设置密钥**（Workers & Pages → africa-membership → Settings → Variables and Secrets，类型选 Secret）：
   - `ADMIN_KEY`：管理员密钥，至少 24 位，建议用密码管理器生成。少于 24 位时后台一律拒绝登录。
   - `RESEND_API_KEY`、`MAIL_FROM`（例如 `出海指南 <noreply@你的域名>`；需先在 Resend 验证你的域名）。
   - `AFDIAN_USER_ID`、`AFDIAN_TOKEN`（爱发电 → 开发者，用于复核订单）。
7. **绑定域名**：Worker → Settings → Domains & Routes → Add Custom Domain。
8. **爱发电回调**：爱发电开发者页面填 Webhook 地址 `https://你的域名/api/afdian/webhook`。

所有密钥只在 Cloudflare / GitHub Secrets 里，不要写进代码、也不要发到聊天里。

## 会员开通规则

- 爱发电付款成功 → 回调 → 用开放接口按订单号复核（防伪造）→ 从付款留言里找邮箱 → 按 `月数 × 31 天` 延期（从当前到期日往后加）。同一订单重复推送只算一次。
- 留言里没有邮箱的订单只记录，管理员在后台“爱发电订单”里手动开通。
- 管理员也可在后台直接给任意邮箱开通、延期或取消会员。
