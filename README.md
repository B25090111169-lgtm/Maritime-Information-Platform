# 出海出运核查工具

一套**跨境合规核查工具**：选进口国、填品类，按官方原文逐项核对认证、清关和港口要求，给出结论、待办清单和每一条依据。

- **出运核查**（`/check/`）：首页首屏即是入口。规则核查；来源没写明的事项保持“未知”。
- **首个品类：非洲建材**。目前覆盖六个进口国及常用港口，条文、来源与更新日志是核查背后的规则底稿。
- **第二个工具：换汇比较**（`/tools/fx/`，人民币→港币，手动录入报价）。
- **维护流程**：AI 起草，维护者对照官方原文核验后发布；条目的核验日期只在实际核对后更新。

本站是**非官方**站点：每条结论都保留原文引用、适用范围、核验日期与复核状态，不构成法律、税务或清关意见。

> 仓库名 `Maritime-Information-Platform` 保持不变（改名会改变公开网址）。

本仓库由原 Next.js 静态原型重构为前后端分离应用：

- `frontend/` — Vue 3（Composition API + `<script setup lang="ts">`）+ TypeScript + Vite + Vue Router 4
- `backend/` — Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2（同步）+ Alembic + Uvicorn
- `content_seed/` — 从原型 `content/` 原样复制的导入原料，**不随前端打包**，不是运行时数据源

本地开发时动态内容可经 `/api/v1` 读 SQLite；**公开站点部署在 GitHub Pages，是纯静态站**（见第 0 节）。

---

## 0. 公开站点（GitHub Pages）

- 地址：`https://continentpass.com/`（自定义域名；未绑定时为 `https://<GitHub 用户名>.github.io/<仓库名>/`）
- 推送到 `main` 后由 `.github/workflows/pages.yml` 自动构建发布，每天北京时间 00:10 也会自动重建一次（刷新“待复核”状态与“近 7 天变更”）。
- 首次需要在仓库 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
- 自定义域名在 **Settings → Pages → Custom domain** 填写（用 Actions 发布时不需要 CNAME 文件）；改动域名后重新运行一次 Deploy 工作流，让站点按新的根路径重建。

构建流程：

1. `backend/app/export_static.py` 用 `content_seed/` 建临时 SQLite，在进程内调用真实 FastAPI 路由，把结果写成 `frontend/public/data/*.json`（不提交到仓库）。
2. 前端 `src/api/client.ts` 读这些 JSON；列表筛选、分页与全文搜索在浏览器内按后端同样的规则计算。
3. 工作流用 `actions/configure-pages` 读取 Pages 设置决定 `VITE_BASE`：绑定自定义域名时为 `/`，否则为 `/<仓库名>/`。Vite 据此构建，构建结束把 `index.html` 复制为 `404.html`，深链接（如 `/e/xxx/`）由前端路由接管。
4. 投稿页不再写数据库：校验后打开预填好的 GitHub Issue（仓库由 `VITE_GITHUB_REPO` 指定），维护者在 Issue 中处理。Issue 公开可见，因此表单不再收集联系方式。

本地预览静态站：

```bash
cd frontend
PYTHON=../backend/.venv/bin/python npm run export-data
npm run build && npm run preview
```

### 0.1 决策助手后端（Render）

`/assistant/` 页面需要实时后端（检索 + 可选大模型整理），GitHub Pages 只能托管静态文件，因此后端单独部署在 Render，前端通过构建变量 `VITE_ASSISTANT_API_BASE` 调用它。其余页面仍是纯静态，不依赖该后端。

1. 登录 <https://dashboard.render.com>，用 GitHub 授权访问本仓库。
2. **New → Blueprint**，选本仓库，Render 会读取根目录 `render.yaml` 创建 `africa-decision-assistant` 服务（免费实例）。
3. 可选：在服务的 **Environment** 里填 `DECISION_LLM_BASE_URL`、`DECISION_LLM_API_KEY`、`DECISION_LLM_MODEL`（OpenAI 兼容接口）。不填时自动降级为“纯检索模式”，照常返回原文依据。密钥只填在 Render，不要提交到仓库。
4. 部署完成后复制服务地址（形如 `https://africa-decision-assistant.onrender.com`），打开 `<地址>/api/v1/health` 应返回 `{"data":{"status":"ok","agent":{...}}}`（`agent` 只报告能力开关，不探活模型）。
5. 回到 GitHub 仓库 **Settings → Secrets and variables → Actions → Variables**，新建变量 `ASSISTANT_API_BASE`，值为上一步的地址（末尾不要带 `/`）。
6. **Actions → Deploy to GitHub Pages → Run workflow** 重建一次站点。

说明：

- 跨域白名单在 `render.yaml` 的 `CORS_ORIGINS` 中，更换域名时同步修改。
- 免费实例闲置约 15 分钟会休眠，首个请求需 30–60 秒唤醒，页面会提示“后端可能正在唤醒”。
- Render 免费实例磁盘不持久：每次启动都会重新建库并从 `content_seed/` 导入已核验条目；助手只读不写，不受影响。
- 未设置 `ASSISTANT_API_BASE` 时，`/assistant/` 页面会显示“暂未接入后端”，提交后给出明确提示，不会发出请求。

### 0.2 决策助手对话模式（多轮，默认关闭）

`/assistant/` 除表单模式外还有一个多轮对话模式（`POST /api/v1/decision-agent`）。它只替换“检索哪些条目”这一步：候选条目由模型分多轮用两个工具（`search_entries`、`get_entry`）决定，结论仍由与表单模式同一份 Stage 4 + Stage 5 代码生成，因此禁语、金额落地、引用归属与降级路径完全一致，返回的 `data` 也与表单模式同构。

| 变量 | 位置 | 说明 |
| --- | --- | --- |
| `DECISION_AGENT_ENABLED` | Render | 后端总开关，默认 `false`；关闭时该接口返回 503 |
| `AGENT_STATE_SECRET` | Render | 多轮状态令牌的 HMAC 密钥，`render.yaml` 首次创建时自动生成；缺失时接口返回 503。改动会让在途会话令牌失效 |
| `AGENT_MAX_STEPS` / `AGENT_MAX_LLM_CALLS` | Render | 单轮规划上限（默认 5 / 3，硬上限 8 / 5）；超预算直接用现有台账作答 |
| `AGENT_LLM_TIMEOUT_SECONDS` | Render | 对话模式专用超时（默认 8 秒），与表单模式的 15 秒互不影响 |
| `AGENT_RATE_LIMIT` | Render | 对话模式独立限频（默认 6 次 / 分钟），超出返回 429 |
| `AGENT_ENABLED` | GitHub Actions Variables | 前端开关，设为 `true` 才在 `/assistant/` 显示“对话模式”按钮 |

说明：

- **会话状态不落库**：每轮返回一个压缩并签名的 `state` 令牌，下一轮原样回传。令牌里存 `(entry_slug, source_url)` 而非自增 `source_id`——Render 每次启动都会重建 SQLite 并重新分配 id，存 id 会在重启后静默指向另一条引文。令牌被篡改、过期（7 天）或版本不符时按新会话处理，不会报错。
- **灰度顺序**：先只把 Render 的 `DECISION_AGENT_ENABLED` 置为 `true`，用 curl 打真实问题看 `status` / `steps` / 延迟；确认无误后再设置仓库变量 `AGENT_ENABLED=true` 并重跑 Deploy 工作流。
- **回滚**：清空 `AGENT_ENABLED` 重建前端即可回到纯表单模式，后端代码不用动。
- **本版不做**：双国比较（需要成对候选，schema 直接拒绝 `mode=compare`，返回 422）。

### 0.3 知乎需求发现与登录（默认关闭）

`/zhihu/` 页用知乎开放平台的热榜与站内搜索发现出海从业者真实在问的问题，用来决定下一条知识库条目写什么；可选的知乎 OAuth 登录只用于显示身份。

**两套凭证互不替代**，这是最容易出错的地方：

| 凭证 | 来源 | 用途 |
| --- | --- | --- |
| **Access Secret** | 知乎开放平台个人中心 | 热榜、站内搜索、回答摘要。请求头 `Authorization: Bearer <secret>` + `X-Request-Timestamp`（秒级，每次请求现算） |
| **App ID / App Key** | 开放平台应用 | 只用于 OAuth 换 token，**不能调业务接口** |

登录后并不能用用户身份调热榜——热榜只认 Access Secret，与是否登录无关。

| 变量 | 位置 | 说明 |
| --- | --- | --- |
| `ZHIHU_ENABLED` | Render | 总开关，默认 `false`；关闭时 `/api/v1/zhihu/*` 返回 503 |
| `ZHIHU_ACCESS_SECRET` | Render | 缺失时接口返回 503 并给出明确文案，**不返回空列表**——空列表会被读成“知乎上没人讨论” |
| `ZHIHU_RATE_LIMIT` | Render | 知乎代理独立限频（默认 30 次 / 分钟），与决策接口互不影响 |
| `ZHIHU_OAUTH_ENABLED` | Render | 登录独立开关；只做需求发现时保持 `false` |
| `ZHIHU_OAUTH_APP_ID` / `ZHIHU_OAUTH_APP_KEY` | Render | OAuth 应用凭证 |
| `ZHIHU_OAUTH_REDIRECT_URI` | Render | 必须指向**后端**地址；平台登记值要逐字一致（协议、域名、端口、路径、尾斜杠） |
| `ZHIHU_SESSION_SECRET` | Render | 本站会话 cookie 的签名密钥，`render.yaml` 首次创建时自动生成 |
| `ZHIHU_BASE_URL` / `ZHIHU_OAUTH_*_URL` | Render（可选） | 端点可覆盖：平台改路径时属于改配置，不必改代码 |

说明：

- **浏览器永不直连知乎**。静态站没有任何能安全存放密钥的位置，所以热榜、搜索、回答摘要全部走后端只读代理 `/api/v1/zhihu/*`；也不对知乎域名开 CORS。
- **热榜有缓存**。它是全站共享数据，后端做了 5 分钟进程内缓存；没有缓存的话每次页面访问都会消耗一次每日额度。搜索按关键词缓存 2 分钟。
- **`question_url` 有域名白名单**。只接受 `https` 的 `zhihu.com/question/<数字>` 与 `zhuanlan.zhihu.com/p/<数字>`，否则这个代理会变成任意 URL 的 SSRF 跳板，非白名单返回 422。
- **额度耗尽不重试**。业务码 `30001`/`30002` 映射成 429，`20001` 映射成 502；重试只会更快烧完每日额度。
- **access token 用完即弃**。回调时用它读一次资料就丢弃，任何地方都不持久化；本站会话 cookie 只装昵称、头像和过期时间（HttpOnly + SameSite=Lax，HTTPS 下加 Secure），所以签名就够，不需要加密。
- **CSRF 只能做到部分防护**。知乎回调不回传 `state`，无法做标准校验；这里用一次性 nonce cookie 挡住跨站静默触发，但挡不住攻击者自行构造完整授权链接。**不要对外宣称“已做 CSRF 防护”。**
- **`uid` 是字符串**。知乎 uid 是 int64，超出 JS 安全整数范围，后端在边界处转成字符串再返回。
- **授权有效期约 1 小时**，文档未提供 refresh token，过期需重新授权；前端显示剩余时间，不静默降级。

**不能越的边界**：知乎是用户生成内容，**不是官方来源**。所以知乎内容不写入 `content_seed/`、不成为 `DecisionCitation`、不放松任何禁语拦截。决策 Agent 的 `zhihu_demand` 工具固定返回 `added=0`，即不写入证据台账，因此 finalize 阶段**无法**引用它；它的输出只用于判断某个问题是否为普遍痛点。一旦混入，“金额必须能在原文找到同一串”的护栏就会失效——知乎回答里的数字看起来同样“有出处”。

---

## 1. 环境要求

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Python | 3.12.x | 已用 3.12.6 实测 |
| Node.js | 22.x | 已用 v24.15 验证构建；`package.json` 声明 `>=22 <23` |
| SQLite | 3.35+ | 通过 Python 标准库 `sqlite3` 使用，无需单独安装 |

---

## 2. 目录结构

```text
frontend/
  src/{router,views,components,api,composables,styles}/
  tests/unit/          # Vitest
  tests/e2e/           # Playwright（含独立临时库启动脚本）
  vite.config.ts       # 开发代理 + 预览代理
  vitest.config.ts
backend/
  app/{api,core,db,models,repositories,schemas,services}/
  app/services/decision_pipeline.py  # 单次问答管线的公开门面（对话模式复用它）
  app/services/agent/                # 对话模式：台账 / 状态令牌 / 工具 / 循环
  app/services/zhihu*.py             # 知乎：HTTP 客户端 / 缓存与白名单 / OAuth 会话
  app/main.py          # FastAPI 应用工厂
  app/cli.py           # 维护 CLI：导入内容、查看/处理投稿
  alembic/             # 显式建表、外键与索引迁移
  tests/               # pytest（每例独立临时 SQLite，真实跑迁移）
  pyproject.toml
  requirements-dev.lock
content_seed/          # 12 分类 / 6 条目 / 5 国 / 3 路径 / 3 服务商 / 6 变更记录 / 45 条引文
.env.example
```

---

## 3. 启动（本地）

### 3.1 后端

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.lock
python -m pip install --no-deps -e '.[dev]'
mkdir -p var
export DATABASE_URL=sqlite:///./var/dev.sqlite3
python -m alembic upgrade head
python -m app.cli import-content --source ../content_seed --dry-run
python -m app.cli import-content --source ../content_seed
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：`GET http://127.0.0.1:8000/api/v1/health`
- `DATABASE_URL` 的相对路径以 `backend/` 为根；`var/` 目录需先创建（应用不在 import 时建表）。
- Alembic 与运行时读同一份 `app/core/config.py` 配置。

### 3.2 前端（另开终端）

```bash
cd frontend
npm ci
npm run typecheck
npm run lint
npm run test
npm run build
npm run dev -- --host 127.0.0.1 --port 5173
```

- 页面：<http://127.0.0.1:5173/>
- 浏览器只用相对路径 `/api/v1`；Vite 开发代理把 `/api` 转发到 `http://127.0.0.1:8000`。

### 3.3 浏览器回归

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

`test:e2e` 自动完成：新建临时目录下的独立 SQLite → `alembic upgrade head` → 导入 `content_seed` → 起后端（8001）→ 前端构建并预览（4173）→ 跑用例。**不会接入开发库**。

---

## 4. 维护流程（改内容）

1. 修改 `content_seed/` 下的 JSON（`entries/*.json` 或 `categories.json`、`paths.json`、`providers.json`、`changelogs.json`）。
2. 在 `changelogs.json` 追加一条说明本次改动的记录（`changeType` 取 `created/updated/verified/expired`；`before` 可为 `null`）。
3. 只有**实际核对过一手资料**才更新该条目的 `lastVerified`；`reviewCycleDays` 决定何时进入“待复核”。
4. 先 dry-run 核对数量与错误：

   ```bash
   python -m app.cli import-content --source ../content_seed --dry-run
   ```

5. 正式导入，CLI 会打印每项 JSON 差量：

   ```bash
   python -m app.cli import-content --source ../content_seed
   ```

导入语义：

- 先整体严格校验（字段、真实日期、HTTPS、状态、正复核周期、slug、分类层级、外键、步骤编号连续、关联条目不可是草稿），**全部通过才在单个事务里写入**；失败整批回滚并输出 `文件:字段路径:原因`。
- 同一份输入重复导入，条目、引文与日志行数不变（自然键 upsert；引文按“条目 + 原数组序号”更新，不按 URL 去重）。
- 未出现在本次输入里的条目与历史日志默认保留；投稿完全不受影响。

### 投稿处理

投稿只入库待人工处理，公开端没有列表或详情接口。

```bash
python -m app.cli submissions list --status pending
python -m app.cli submissions show <id>
python -m app.cli submissions mark <id> --status accepted   # 或 rejected
```

`mark` 只改处理状态，**不会发布或修改条目**。

---

## 5. 业务规则要点

- **公开边界**：公开切片为 `status IN ('published','expired')`；`draft` 不出现在详情、卡片、搜索、来源、路径、国别、关联、日志、统计或筛选选项中。该过滤在计数与分页之前执行。
- **复核状态**：`review_due_date = last_verified + review_cycle_days`；`expired → 已失效` 优先；`published` 且 `today >= review_due_date` 为 `due`（待复核），否则 `current`（已核验）。待复核不是失效，也不回写 `status`。日期统一由后端可注入业务时钟按 `Asia/Shanghai` 当地日历日计算。
- **缺失值**：`cost` / `duration` 为 `null` 显示“官方来源未说明”；`published_at` 为 `null` 显示“发布日期未注明”。`cost_kind` 独立管理，仅来源明确免费才是 `free`；本批 6 条中尼日利亚与乌干达为 `paid`，其余为 `unknown`。
- **搜索**：Unicode NFKC + casefold 归一化后建立可检索文本，SQLAlchemy 参数绑定的 `LIKE`（`autoescape=True`），`%` 与 `_` 按字面匹配。查询词归一化后最长 120 字符、最多 12 个 token，每个 token 至少命中某字段；排序按标题命中数、摘要命中数、`last_verified` 降序、`slug` 升序。摘要以结构化片段返回（`matched` 标记），前端用 `<mark>` 渲染，不返回 HTML。
- **投稿**：`description` 1–4000 字；`suggestion` ≤4000、`contact` ≤200、`source_url` ≤2048；`correction` 必须关联已公开条目；来源链接只接受 HTTPS、有主机名、无内嵌凭据。请求体上限 32 KiB，单进程按客户端 IP 每分钟 5 次限频（返回 429），不盲信 `X-Forwarded-For`。请求、报错与访问日志都不记录联系方式与表单内容。
- **出运核查（`/check/`）**：纯前端规则核查。读取 `controls.json`、`ports.json` / `ports/*.json` 与条目 JSON，在浏览器内生成三栏结论、目的国要求、两港共用 / 分港差异、暂缺的价格船期陆运和可复制清单；条件全部写在 URL query（`to`、`ports`、`product`、`stage`、`hs`、`cert`、`via`）。规则在 `frontend/src/check/engine.ts`：未定进口国先追问、不从港口反推；关键认证条目待复核 / 已失效 / 读取失败时只给“先核实，暂不确认”；港口页要点标“站内参考，待核实”；任何结论都不含放行含义。用户录入的货代报价只在同币种、箱型、数量、起终点、包含项一致且未过期时才比较（`check/quotes.ts`）。
- **换汇比较（`/tools/fx/`，页脚“实用工具”）**：CNY→HKD，用户手动录入报价，统一换算为“每 1 HKD 需多少 CNY”；固定预算按净到账降序、固定到账按总付款升序；费用 / 时效未知、过期、类型混排或优惠资格未确认时不给“最划算”（`frontend/src/tools/fx.ts`）。不取实时牌价、不画走势。
- **真实 AI 未接入**：GitHub Pages 是纯静态站，接模型需单独托管服务端与 API 密钥（密钥不得进前端包）。
- **Markdown**：禁用原始 HTML，渲染结果再经 DOMPurify 净化，链接协议限定 `https/http/mailto`；外链统一带 `rel="noopener noreferrer"`。

---

## 6. 测试

```bash
# 后端：真实临时 SQLite + 真实迁移
cd backend && python -m pytest -q

# 前端单测 / 类型 / 风格 / 构建
cd frontend && npm run test && npm run typecheck && npm run lint && npm run build

# 浏览器回归
cd frontend && npm run test:e2e
```

覆盖要点：对话模式的台账去重与投影、状态令牌往返/篡改/过期、工具参数校验、规划失败与工具异常不中断会话、步数与模型调用预算、追问去重、仅失效条目与无公开条目回到“证据不足”、禁语与无出处金额仍被拦截、503/429/422 三条路径；知乎鉴权头与时间戳每次重算、参数越界被截断、业务码到 HTTP 的映射、热榜缓存只打一次上游、未配置时报 503 而非空列表、`question_url` 白名单拒绝 SSRF、翻页只认 `NextOffset`、nonce 与会话 cookie 的篡改/过期、int64 uid 转字符串不丢精度、access token 不出现在 cookie 与响应里、知乎内容不进证据台账；空库迁移；重复导入计数不变；无效日期 / 重复 slug / 错误外键 / 草稿引用 / 步骤乱序 / 非 HTTPS 的受控失败且不部分改写；`--dry-run` 不写库；草稿不泄露、失效标记、到期当天为待复核；`q=PVoC`、连续中文短语、大小写、`%`/`_` 字面值、高亮安全、筛选 AND、分页总数；纠错预填、HTTPS 校验、非公开条目不可关联、过大请求 413、限频 429、重启后仍可由 CLI 查到；390×844 与 1440×1000 视口、键盘可达与错误定位。

---

## 7. 故障排查

| 现象 | 处理 |
| --- | --- |
| 页面显示“内容读取失败” | 后端未启动或端口不符；确认 `uvicorn` 在 8000 运行，`curl http://127.0.0.1:8000/api/v1/health` |
| `/api/v1/*` 返回 503 | 数据库文件缺失或不可写；检查 `DATABASE_URL` 与 `backend/var/` 权限，然后重跑 `alembic upgrade head` |
| `alembic upgrade head` 报 `no such table` | 未先迁移就导入；按 3.1 顺序执行 |
| 导入报 `文件:字段:原因` | 按提示修 JSON；整批未写入，库仍是导入前状态 |
| `npm ci` 失败 | Node 版本不匹配（需 22.x）；`node -v` 确认 |
| e2e 起不来 | 8001/4173 端口被占用；用 `E2E_API_PORT` / `E2E_WEB_PORT` 换端口 |
| 中文搜索结果为空 | 查询词超过 120 字符或 12 个 token 会返回 422；缩短后重试 |

---

## 8. 已知边界

- 只本地运行：不创建云资源、不发布外网、不调用第三方服务补功能。
- 生产数据库未定；SQLite 上的迁移与测试通过**不代表** PostgreSQL 兼容，切换需另跑迁移与测试。
- 单进程内存限频是首版限制；多进程公开部署前需另做共享限流与隐私留存策略。
- 源数据中的核验日期是导入记录，不是本次重新核验的日期；本仓库未访问或改写任何外部来源。

## 官方动态（每日自动抓取）

`.github/workflows/policy-watch.yml` 每天北京时间 23:40 运行 `backend/app/policy_watch.py`：

- 抓取 `policy_watch/sources.json` 里列出的各国监管机构通知页（SON、KEBS、TBS、UNBS、GSA、NRCS、南非政府公报），新出现的链接记为新通知；
- 比对条目引用的官方来源页正文（PDF 比对文件指纹），变化前后的文字快照存在 `policy_watch/snapshots/`；
- 结果写入 `policy_watch/feed.json` 并提交，网站 `/updates/` 和首页“官方动态”分带读取它；有新通知或来源页变化时自动开一个 GitHub Issue，等人工核对。
- 只“发现并提醒”，不改写条目，也不改核验日期。抓不到的站点如实显示失败原因。

第一次成功抓到某个站点时，页面上已有的通知只作为基线，不算新发现。增减监测站点只需改 `sources.json`。也可以在 Actions 页面手动运行 “Policy watch”。


## 会员版（带后端）

`worker/` 是会员后端（Cloudflare Worker + D1）：邮箱验证码登录、会员校验、会员内容只从服务器返回、`/admin/` 管理员后台、爱发电订单自动开通。部署和本地开发见 [worker/README.md](worker/README.md)，设计见 `docs/superpowers/specs/2026-12-05-paid-membership-design.md`。
