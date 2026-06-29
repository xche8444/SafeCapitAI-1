# Chart Pattern 模块前后端完全融合方案

> 状态：**需求一～四代码已实现（待本地 docker build / up 验证）；需求五（鉴权统一）待客户确认后进行**
> 作者：SafeCapitAI-1 团队
> 适用决策：**保留 Flask 作内部服务 + 统一网关 + 暂留 Neon 数据库**
> 客户背景：Burak 先前同意"先用按钮/导航跳转过渡，稳定后再完整融合"（WhatsApp 17:36）；现要求"先正确部署到可访问环境，再与前后端完整融合，不再依赖本地跳转"。本次即推进该完整融合 + 上线。

---

## 1. 背景与问题

客户（Burak）反馈：Chart Pattern 模块并未真正集成进系统，当前实现只是把用户**跳转到另一个页面**；而那个页面没有部署在任何 server / instance / container 上，仍在请求 `localhost:3100`，因此在**线上环境完全用不了**。要求：先把模块部署到可访问的环境，再和前后端真正打通，而不是依赖本地跳转。

### 现状证据（代码层面已核实）

- `frontend/src/components/Navbar.js`
  - L52-53：`const CHART_PATTERN_URL = import.meta.env.VITE_CHART_PATTERN_URL || 'http://localhost:3100';`
  - L264-270 `ChartPatternButton`：`<a href={CHART_PATTERN_URL} target="_blank">` —— 点击在新标签页打开 `localhost:3100`。
  - L610-616：移动端 `window.open(CHART_PATTERN_URL, '_blank')`。
- `docker-compose.yml`：服务只有 `redis / db / db-init / backend / frontend / data`，**没有任何 CS50_6 / Chart Pattern 服务**（grep 全仓 0 处引用）。→ 线上没有 3100，按钮即死链。
- `CS50_6/MERGE_NOTES.md`：CS50_6 是被整文件夹拷入的**自成一体应用**，"不与外层 SafeCapitAI-1 共享代码、框架或数据库"。
- `CS50_6/frontend/vite.config.ts`：dev 端口 3100，`/api` 代理到 `http://localhost:5001` 并 `rewrite` 去掉 `/api` 前缀。
- `CS50_6/Safeguard/backend/app.py`：Flask，端口 5001，蓝图**无 url_prefix**（路由在根，如 `/patterns`、`/kline`、`/news`、`/auth/login`），`CORS(app)` 全开；启动时建表、跑后台调度器（APScheduler：1h/1d/1wk + 新闻刷新）。
- `CS50_6/frontend/src/services/api.ts`：axios `baseURL='/api'`，鉴权用 **自己的** localStorage token（`safeguardAccessToken`）+ demo email 头 —— 与主站 JWT 是两套。

> 澄清：`frontend/src/comp5703-original/` 不是 Chart Pattern 前端，而是"资产负债表脆弱度看板"（COMP5703 fragility dashboard）的原始前端，调用 `/companies`、`/dashboard`、`/m5`（对应 FastAPI 的 `comp5703_app`）。真正的 Chart Pattern 前端在 `CS50_6/frontend`。

---

## 2. 目标与方案选型（已确认）

| 维度 | 选择 | 说明 |
|---|---|---|
| 后端 | **保留 Flask 作内部服务 + 统一网关** | Flask 仍跑在容器内，不对外暴露端口；通过主站 Nginx 反向代理统一到一个域名。不重写成 FastAPI（186 文件 + ML + 调度器，风险高）。 |
| 数据库 | **暂留 Neon** | Chart Pattern 相关表继续用 Neon，连接串走环境变量注入；迁库到 TimescaleDB 列为后续任务。 |
| 前端 | **同源融合**（见 §5） | 去掉 `localhost:3100`，让 Chart Pattern 在同一个域名下访问，并由主站导航进入。 |
| 交付 | **先文档后代码** | 本文确认后再动代码。 |

**"完全融合"的验收口径**：用户在主站点击导航 → 进入 Chart Pattern → 页面与接口都走**同一个域名（同源）**，线上正常工作，无任何 `localhost` 依赖，且共享一套登录态。

---

## 3. 目标架构

```
                         浏览器 (https://safecapitai.com)
                                   │
                          ┌────────▼─────────┐
                          │  frontend (Nginx) │   :80   (主站 SPA + 反代网关)
                          └───┬───────┬───────┘
            /api/  /v1/  /docs│       │ /chart/  +  /chart-api/
                              │       │
                ┌─────────────▼┐   ┌──▼──────────────────────┐
                │ backend       │   │ chart-backend (Flask)   │
                │ FastAPI :8000 │   │ :5001 (仅容器内)         │
                └───────┬───────┘   └───────────┬─────────────┘
                        │                       │
            ┌───────────▼──────┐         ┌──────▼───────┐
            │ db (TimescaleDB) │         │ Neon (云)     │
            │ + redis          │         └──────────────┘
            └──────────────────┘
                (chart-worker: 可选 RQ worker，与 chart-backend 共享代码)
```

### 路由 / 端口规划

| 路径（对外，同源） | 反代目标（容器内） | 用途 |
|---|---|---|
| `/`、`/dashboard`、`/chat` … | 静态文件 | 主站 SPA |
| `/api/*` | `backend:8000/api/` | 主站 FastAPI（**不变**） |
| `/v1/*`、`/docs`、`/insights` … | `backend:8000` | 主站（**不变**） |
| **`/chart/`** | 静态文件（CS50_6 构建产物） | Chart Pattern SPA 页面 |
| **`/chart-api/`** | `chart-backend:5001/` | Chart Pattern 的 Flask 接口 |

> **关键冲突点**：两边都用 `/api`。解决办法是给 Chart Pattern 单独分配 `/chart-api/` 前缀（见 §4.3），主站的 `/api/` 完全不动，零回归风险。

---

## 4. 后端融合（Flask 作内部服务 + 统一网关）

### 4.1 给 CS50_6 写 Dockerfile

新增 `CS50_6/Safeguard/Dockerfile`：
- 基础镜像 `python:3.11-slim`（与主 backend 一致，便于复用）。
- 安装系统依赖（`build-essential libpq-dev`，因 psycopg2 + ML 库）。
- `pip install -r requirements.txt`。
- 拷贝 `Safeguard/` 全部代码（含 `models/` 的 .pkl）。
- 启动用 **gunicorn**（生产级，替代 `app.run` 的 debug server）：
  `gunicorn -w 2 -b 0.0.0.0:5001 --chdir backend app:app`
  - ⚠️ 注意：app.py 里有 APScheduler 后台调度器。多 worker 会重复跑调度。建议：调度器只在单独的进程（或 `chart-worker`）里跑，gunicorn web worker 用 `SAFEGUARD_DISABLE_SCHEDULER=1` 关闭，避免重复刷新。

### 4.2 docker-compose 新增服务

在根 `docker-compose.yml` 增加：
```yaml
  chart-backend:
    build:
      context: ./CS50_6/Safeguard
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file:
      - ./CS50_6/Safeguard/.env        # Neon DATABASE_URL + API keys（见 4.4）
    environment:
      SAFEGUARD_DISABLE_SCHEDULER: "1"  # web 进程不跑调度
      SAFEGUARD_BULK_REFRESH_MODE: "off"
    expose:
      - "5001"                          # 仅容器内可见，不 ports 对外
    # 不写 ports，外部访问只能经 frontend 反代

  chart-scheduler:                      # 可选：单独进程跑调度/刷新
    build:
      context: ./CS50_6/Safeguard
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file:
      - ./CS50_6/Safeguard/.env
    command: ["python", "backend/app.py"]   # 保留调度器的那份
    depends_on:
      - chart-backend
```
并把 `frontend` 的 `depends_on` 加上 `chart-backend`。

### 4.3 Nginx 反代（统一网关）

在 `frontend/nginx.conf` 的 `server {}` 内新增两段（放在 `location / {}` 之前）：
```nginx
    # Chart Pattern 接口 → Flask（去掉 /chart-api 前缀转发到根路由）
    location /chart-api/ {
        limit_req zone=api_limit burst=20 nodelay;
        proxy_pass http://chart-backend:5001/;   # 末尾 / 会剥掉 /chart-api/
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Chart Pattern 前端（独立构建产物，base=/chart/）
    location /chart/ {
        alias /usr/share/nginx/html/chart/;
        try_files $uri $uri/ /chart/index.html;   # SPA 回退
    }
```

### 4.4 环境变量 / Neon 连接

- `CS50_6/Safeguard/.env` 已含 Neon `DATABASE_URL` 和各 API key —— **不要写进镜像层**，用 compose `env_file` 注入（上面已做）。
- 在 `.gitignore` 确认该 `.env` 不入库（含密钥）；线上用部署机的 `.env` 或 secret 管理。
- 复核 app.py 的 `load_dotenv(... "..", ".env")`：容器内路径要保证 `.env` 仍在 `Safeguard/.env`（env_file 注入后即使没文件也能跑）。

---

## 5. 前端融合

CS50_6 前端是**独立的 React 19 + Router 7 + Tailwind v4 + i18next** 应用，主站是 **React (JS) + 自研 i18n babel 插件 + 不同 Vite/Tailwind 版本**。把两套源码直接合进一个构建里冲突大、收益低。推荐**同源子应用**方案：

### 方案（推荐）：同源子应用 `/chart/`

1. 修改 `CS50_6/frontend/vite.config.ts`：
   - 增加 `base: '/chart/'`（让构建产物按 `/chart/` 前缀加载资源）。
   - dev proxy 的 target 改成环境变量；不再写死。
2. 修改 `CS50_6/frontend/src/services/api.ts`：`baseURL` 从 `'/api'` 改为 `'/chart-api'`（与 §4.3 的 nginx 路径对齐）。同样改 `auth.ts` 里任何写死 `/api` 的地方。
3. 构建：`cd CS50_6/frontend && npm install && npm run build` → 产物 `dist/` 拷到主 `frontend` 镜像的 `/usr/share/nginx/html/chart/`（在 `frontend/Dockerfile` 的构建阶段加一步多阶段拷贝，或挂载）。
4. 修改 `frontend/src/components/Navbar.js`：
   - 删除 `localhost:3100` 默认值，改为同源相对路径：
     `const CHART_PATTERN_URL = '/chart/';`
   - `ChartPatternButton` 可改成站内跳转（`<a href="/chart/">`，可去掉 `target="_blank"`，体验更像一体）。

> 结果：用户点导航 → `/chart/` 同域加载 Chart Pattern SPA → 它的接口打 `/chart-api/*` → nginx 反代到内部 Flask。**全程同源、无 localhost、线上可用。**

### 备选方案（更"彻底融合"，工作量大，列为后续）

把 Chart Pattern 的页面用主站的 React/技术栈重写为主站路由（如 `/analysis/chart-pattern`），完全共用主站 Layout/导航/鉴权。视觉与代码最统一，但等于重做前端，建议二期再做。

---

## 6. 鉴权与计费统一

现状：CS50_6 有自己的 `/auth`、`/billing`（独立 JWT + demo token）。主站也有 JWT + billing（Dashboard 那个 "Upgrade for chart pattern insights" 锁图标说明本就要做权限门控）。

一期最小可用：
- 保留 CS50_6 自带的 demo/token 机制，先让功能在线上跑通。

二期统一（建议）：
- 在 nginx `/chart-api/` 层校验主站 JWT，或让 Flask 接受主站签发的 token（共享 JWT secret / 引入校验中间件）。
- 主站登录态 → 透传给 `/chart/` 子应用（同域可共享 cookie 或在跳转时带 token）。
- 用主站 billing 控制是否放行 Chart Pattern（替换掉 Dashboard 的"锁"占位）。

---

## 7. 分阶段实施步骤与验收

**Phase 1 — 后端上线（"线上能用"）**
1. 写 `CS50_6/Safeguard/Dockerfile`（gunicorn + 关调度）。
2. compose 加 `chart-backend`（+ 可选 `chart-scheduler`）。
3. nginx 加 `/chart-api/` 反代。
4. 验收：`docker compose up -d` 后，容器内 `curl http://chart-backend:5001/patterns` 通；经网关 `curl http://localhost:3000/chart-api/patterns`（或健康路由）返回 200。

**Phase 2 — 前端同源接入**
1. CS50_6 前端 `base=/chart/`、`baseURL=/chart-api`，构建产物进 nginx `/chart/`。
2. Navbar 去 localhost，改 `/chart/`。
3. 验收：浏览器开 `http://localhost:3000/chart/` 正常渲染；从主站导航点进去可用；网络面板里请求都是同源 `/chart-api/*`，无 `localhost:3100`。

**Phase 3 — 鉴权/计费统一（可二期）**
1. JWT 打通 + billing 门控。
2. 验收：未登录/无权限用户被正确拦截；登录用户免重复登录直接使用。

**Phase 4 —（可选，后续）数据库迁移 Neon → TimescaleDB。**

---

## 8. 改动文件清单（精确）

| 文件 | 动作 |
|---|---|
| `CS50_6/Safeguard/Dockerfile` | **新增**（gunicorn 启动，关调度） |
| `docker-compose.yml` | 新增 `chart-backend`（+ `chart-scheduler`）；`frontend.depends_on` 加 chart-backend |
| `docker-compose.dev.yml` | 同步加 dev 版（热重载，可暴露 5001 便于调试） |
| `frontend/nginx.conf` | 新增 `location /chart-api/` 和 `location /chart/` |
| `frontend/Dockerfile` | 构建阶段新增"构建 CS50_6 前端并拷到 `html/chart/`"（多阶段） |
| `CS50_6/frontend/vite.config.ts` | 加 `base: '/chart/'`；proxy target 改环境变量 |
| `CS50_6/frontend/src/services/api.ts` | `baseURL: '/api'` → `'/chart-api'` |
| `CS50_6/frontend/src/services/auth.ts` | 同步改写死的 `/api`（若有） |
| `frontend/src/components/Navbar.js` | `CHART_PATTERN_URL` 改 `'/chart/'`，去掉 localhost 与 `target=_blank`（可选） |
| `.env` / 部署密钥 | 注入 Neon `DATABASE_URL` 与 API keys，确认不入库 |

---

## 9. 风险与注意点

- **APScheduler 重复执行**：gunicorn 多 worker 会让每个 worker 各跑一份调度器/启动刷新。务必 web 进程关调度（`SAFEGUARD_DISABLE_SCHEDULER=1` + `SAFEGUARD_BULK_REFRESH_MODE=off`），调度交给单独进程。
- **`/api` 前缀冲突**：必须用 `/chart-api/` 隔离，切勿把 `/api` 混转，否则会破坏主站。
- **Neon 网络出口**：容器需能访问外网 Neon；注意 compose 里 `data` 服务设了 `NO_PROXY`，chart-backend 若在代理环境也要配好代理/直连。
- **镜像体积/构建时间**：CS50_6 依赖含 ML 库（lightgbm 等）+ .pkl 模型，镜像会偏大、首次构建慢。
- **CORS**：走同源反代后，CS50_6 的 `CORS(app)` 可收紧或保留（同源后非必需）。
- **首屏冷启动**：yfinance 拉取慢（api.ts 超时设了 60s），调度/刷新放后台进程，避免阻塞 web。
- **静态资源 base 路径**：`/chart/` 子路径若 `base` 没配对，会出现资源 404 白屏 —— Phase 2 重点自测项。

---

## 10. 待确认的开放问题

1. 前端用**同源子应用 `/chart/`（推荐，快）** 还是 **重写进主站路由（彻底，慢）**？本方案默认前者。
2. 鉴权一期先用 CS50_6 自带 demo token、二期再统一 JWT —— 是否接受？
3. 线上部署目标是否就是这套 `docker compose`（单机）？有没有指定的服务器 / 云实例 / 反代域名？
4. Neon 暂留，是否给迁移 TimescaleDB 排一个二期时间点？
5. Chart Pattern 是否要做**付费门控**（接主站 billing），还是先全员开放？

---

## 11. 实施记录（需求一～四已落地）

> 下列为本轮已完成的实际代码改动。与上文方案的唯一偏差：**前端不再合并进主 nginx 镜像**（根 `.dockerignore` 排除了 `frontend/`，且为避免把主站构建复杂化），改为给 Chart Pattern 前端一个**独立 nginx 容器**，主 nginx 退化为纯网关反代 `/chart/`。架构更解耦，对主站零侵入。

### 数据流（线上，已实现）

```
浏览器 → /chart/        → 主 nginx(frontend) → chart-frontend (nginx, SPA, base=/chart/)
浏览器 → /chart-api/*    → 主 nginx(frontend) → chart-backend  (Flask/gunicorn :5001) → Neon
主站   → /api/*          → backend (FastAPI :8000)   ← 完全未改动
```

### 新建文件

| 文件 | 作用 |
|---|---|
| `CS50_6/Safeguard/Dockerfile` | Flask 生产镜像；gunicorn（2 workers / 4 threads / timeout 120s）；apt 装 `build-essential libpq-dev libgomp1`（lightgbm/xgboost 的 OpenMP）；pip 补装 `gunicorn`；`--chdir backend app:app` |
| `CS50_6/Safeguard/.dockerignore` | 把 `.env`/`*.env`、`__pycache__`、`data/charts/`、`*.log` 挡在镜像外（密钥不入镜像层，运行时由 compose `env_file` 注入） |
| `CS50_6/frontend/Dockerfile` | Node 构建（`npm install --legacy-peer-deps` + `npm run build`）→ nginx 提供静态产物到 `html/chart` |
| `CS50_6/frontend/nginx.conf` | `/chart/` 的 SPA fallback；`/` 302 到 `/chart/` |

### 修改文件

| 文件 | 改动 |
|---|---|
| `docker-compose.yml` | 新增 `chart-backend`（仅 `expose: 5001`，关调度/刷新：`SAFEGUARD_DISABLE_SCHEDULER=1`、`SAFEGUARD_BULK_REFRESH_MODE=off`、`SAFEGUARD_DISABLE_STARTUP_REFRESH=1`，带 healthcheck）、`chart-scheduler`（复用同镜像，`python backend/app.py` 跑 APScheduler+刷新）、`chart-frontend`（内部 nginx）；`frontend.depends_on` 增加这两者，用 `service_started`（不让主站被 chart 健康度阻塞） |
| `frontend/nginx.conf` | 新增 `location /chart-api/`（反代 `chart-backend:5001/`，剥前缀，`proxy_read/send_timeout 120s`）与 `location /chart/`（反代 `chart-frontend`，保留前缀）；**`location /api/` 未改** |
| `CS50_6/frontend/vite.config.ts` | 加 `base: '/chart/'`；dev proxy 由 `/api` 改为 `/chart-api`（target 走 `VITE_CHART_API_TARGET`，默认 `localhost:5001`） |
| `CS50_6/frontend/src/services/api.ts` | axios `baseURL: '/api'` → `'/chart-api'`（`auth.ts` 复用该实例，无需另改） |
| `frontend/src/components/Navbar.js` | `CHART_PATTERN_URL` 默认值 `http://localhost:3100` → 同源 `'/chart/'`（仍可用 `VITE_CHART_PATTERN_URL` 覆盖给本地 dev） |

### 关键设计点

- **`/api` 前缀冲突已隔离**：Chart Pattern 全部走 `/chart-api/`，主站 `/api/` 零改动、零回归。
- **调度器单进程**：gunicorn web worker 关调度，调度/刷新交给独立 `chart-scheduler`，避免多 worker 重复刷新。
- **密钥治理**：`.env` 已被根 `.gitignore`（`.env`/`*.env`）覆盖；镜像层经 `.dockerignore` 排除；运行期 `env_file` 注入。
  - ⚠️ 待团队确认：`git ls-files CS50_6/Safeguard/.env` 检查是否曾被强制纳入版本库；若有，执行 `git rm --cached CS50_6/Safeguard/.env` 并轮换密钥。

### 验证步骤（需在装有 Docker 的机器上执行）

```bash
cd D:\CAPSTONE5703\SafeCapitAI-1
docker compose config                                   # 校验 compose 语法 + 三个 chart 服务在列
docker compose build chart-backend chart-frontend       # 重点验证两个新镜像可构建
docker compose up -d
# 浏览器开 http://localhost:3000/chart/ → Chart Pattern 应正常加载
# 网络面板请求应全为 /chart-api/...，无 localhost:3100 / 5001
```

最易踩点：①`chart-frontend` 构建跑 `tsc -b && vite build`，TS 类型错误会导致构建失败；②`chart-backend` 首次构建慢、镜像大（ML 库 + .pkl 模型），需确认容器能连 Neon（出口网络/代理）。

### 本轮未做（后续）

- **需求五 / Phase 3 鉴权与计费统一**：当前 Chart Pattern 仍用自带 token，未接主站 JWT/billing —— 待客户确认权限策略后实施。
- **部署形态**：当前为同源子路径 `/chart/`；若客户指定独立子域名或特定 AWS 形态，再调网关。
- **Phase 4 数据库迁移**：Neon → TimescaleDB，列为后续。

---

确认以上后，我按 Phase 1 → 2 顺序开始改代码。（注：需求一～四对应的 Phase 1、2 代码已完成，见 §11。）
