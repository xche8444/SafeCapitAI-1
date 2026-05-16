# 2026-05-08 SafeCapitAI 客户需求整合工作记录

## 1. 文档目的

本文档记录 2026-05-08 这一轮客户需求的完整实现情况，包括需求拆解、难度分类、代码改动范围、Docker 刷新方式、数据库与数据导入、验证结果、已知残余风险和后续可选优化。

本轮客户要求的核心原则：

- 项目运行在 Docker 上，更新后需要刷入 Docker。
- 不能 force recreate。
- 后端改动优先直接复制文件进容器并重启对应服务，节省时间。
- `task_asset/` 只作为交付资源来源，不能在运行时代码中直接引用 `task_asset/` 路径。
- 对复杂的 Calendar 与 Guide 需求，在获取足够信息后创建 subagent 并分工。
- 最终需要从用户视角在浏览器中实际检查。

## 2. 总体结论

本轮 1-9 项客户需求均已完成并刷入当前运行中的 Docker 环境。

已完成内容概览：

- 全站品牌从 `SafeGuard` / `Safeguard` 更新为固定品牌名 `SafeCapitAI`。
- 新 logo 已从 `task_asset/new_logo` 复制并整合到项目内资源目录。
- Calendar 已从外部项目中提取核心功能，并接入现有前端页面、后端 API、数据库 schema、数据导入脚本和 scheduler。
- Guide 已基于 `task_asset/GUIDE UI` 补齐现有页面缺失内容，并重新组织结构。
- 语言切换后品牌名保持固定，不再被翻译为土耳其语或其他含义。
- Portfolio 饼图区域与左侧栏已放大，桌面左侧宽度约 1/4。
- LandingChat 与 Footer 已按客户给的新文件合理整合。
- Psychological evaluation 问卷后的资产选择界面已使用 `QuestionCard` 方案改善。
- Terms of Service、Legal Center、FAQ、Privacy、Contact 等 footer 内容页已集成。
- `task_asset/changed_files` 中 Support/Contact/Privacy 相关结构已合理吸收。
- 前端 build 通过，后端 Python 编译通过，Calendar API 和数据导入验证通过。
- Docker 已更新，未使用 force recreate。

## 3. 需求难度与分类

| 客户需求 | 难度 | 分类 | 本轮处理方式 |
| --- | --- | --- | --- |
| 1. SafeGuard -> SafeCapitAI 全站改名和新 logo | 中 | 全局品牌/i18n/静态资源 | 全站搜索替换、逐页核对、logo 复制到项目内并替换引用 |
| 2. Calendar integration | 高 | 新功能跨前后端/DB/数据链路 | 创建 subagent 负责 Calendar 主体整合，主线程复核、修正、导入数据并刷 Docker |
| 3. Guide UI 补齐和结构改善 | 高 | 页面结构/内容整合 | 创建 subagent 负责 Guide 页面整合，主线程复核 |
| 4. 多语言下品牌名不能被翻译 | 中 | i18n/品牌保护 | 修复翻译入口和 locale pack，确保 `SafeCapitAI` 原样保留 |
| 5. Portfolio pie chart section 太小 | 低 | UI 布局 | 调整 Portfolio 左栏和饼图尺寸 |
| 6. LandingChat_new 和 Footer 整合 | 中 | 首页/聊天入口/footer | 保留现有智能流程，吸收新文案和 footer links |
| 7. Psychological evaluation 后股票屏幕混乱 | 中 | 问卷/资产选择 UI | 整合 `QuestionCard`，优化问卷后的资产选择流程 |
| 8. Terms / Legal Center / FAQ footer 内容 | 中 | 法务页面/路由/footer | 新增页面并接入 App routes 与 Footer |
| 9. Support section fixed file | 中 | Contact/Support/配置 | 从 `changed_files` 中提取可用结构，整合为 Contact/Privacy/config |

## 4. Subagent 分工记录

本轮按客户要求对复杂且占上下文的两项任务使用了 subagent。

### Calendar subagent

- Agent ID: `019e0793-ccb0-7fa2-9263-7c5fbe6ae2fe`
- 主要任务：从 `task_asset/financial-calendar` 提取 Calendar 部分并接入现有系统。
- 主要输出：
  - `frontend/src/pages/CalendarPage.js`
  - `frontend/src/pages/Calendar.css`
  - `frontend/src/services/api.js`
  - `backend/presentation/routes.py`
  - `backend/database/scripts/data_request.py`
  - `backend/database/schema/create_tables.sql`
  - `backend/database/schema/create_index.sql`
  - `backend/test_calendar_endpoints.py`

### Guide subagent

- Agent ID: `019e0793-f3da-7333-8c1d-ae85d4bcc98c`
- 主要任务：评估并整合 `task_asset/GUIDE UI`，补齐当前 Guide 页缺失内容，改善整体结构。
- 主要输出：
  - `frontend/src/pages/Userguide.js`

## 5. 详细需求实现说明

### 5.1 品牌名 SafeCapitAI 全站更新

改动目标：

- 所有页面、旧项目页、portfolio 页、footer、登录/注册/支付相关页面都统一显示 `SafeCapitAI`。
- 不再显示 `SafeGuard`、`Safeguard` 或拆分写法 `Safe Guard`。
- 多语言环境中品牌名也必须保持固定。

涉及文件：

- `frontend/index.html`
- `frontend/public/index.html`
- `frontend/src/App.js`
- `frontend/src/components/Navbar.js`
- `frontend/src/components/Footer.js`
- `frontend/src/components/LegalAccessGate.js`
- `frontend/src/pages/LandingChat_new.js`
- `frontend/src/pages/LandingChatSmart.js`
- `frontend/src/pages/Login.js`
- `frontend/src/pages/Signup.js`
- `frontend/src/pages/Pricing.js`
- `frontend/src/pages/Checkout.jsx`
- `frontend/src/pages/PaymentCancel.jsx`
- `frontend/src/components/payment/AppleGooglePayButton.jsx`
- `backend/application/main.py`
- `backend/application/clients/chat_logic.py`
- `backend/application/services/messages/module_intelligence.py`
- `backend/application/services/messages/service.py`
- `backend/application/services/news/marketaux.py`
- `backend/application/services/portfolio/service.py`

具体实现：

- HTML title 更新为 `SafeCapitAI - AI Investment Assistant`。
- Navbar、Login、LandingChat、Footer 中可见品牌文本统一更新。
- 支付默认 label 从 `SafeGuard Subscription` 改为 `SafeCapitAI Subscription`。
- 后端 API title、user agent、消息智能模块中的产品名统一替换。
- 对旧品牌做静态搜索，最终只剩 `accountSafeguards`、`safeguards` 这类法律/安全语义中的普通英文单词，不是品牌名。

### 5.2 新 logo 整合

资源来源：

- `task_asset/new_logo`

项目内新增资源：

- `frontend/src/picture/safecapitai-logo-transparent.png`
- `frontend/src/picture/safecapitai-logo-white.png`
- `frontend/src/picture/safecapitai-logo-black.png`
- `frontend/src/picture/safecapitai-mark.png`

使用位置：

- Navbar 品牌区域
- Login 页品牌/工作区视觉
- LandingChat 页面
- Footer 品牌区

处理原则：

- 没有在运行时代码中直接引用 `task_asset/`。
- logo 已复制进 `frontend/src/picture/`，由 Vite build 打包。
- 构建产物中可见 `dist/assets/safecapitai-mark-*.png`。

### 5.3 Calendar integration

资源来源：

- `task_asset/financial-calendar`

整合后的前端：

- `frontend/src/pages/CalendarPage.js`
- `frontend/src/pages/Calendar.css`
- `frontend/src/services/api.js`

前端功能：

- 保留现有应用风格。
- 接入统一 Calendar API。
- 支持 earnings 与 economic events。
- 页面展示事件日历、事件列表和卡片信息。
- 浏览器验证时 Calendar 页面能看到 earnings 事件。

新增后端 API：

- `GET /v1/calendar/earnings`
- `GET /v1/calendar/economic-events`
- `GET /v1/calendar/events`

涉及后端文件：

- `backend/presentation/routes.py`
- `backend/database/scripts/data_request.py`

新增数据读取函数：

- `get_economic_events`
- `get_earnings_events`
- `get_combined_calendar_events`

数据库新增表：

- `reference.economic_events`
- `reference.earnings_calendar`

数据库新增索引：

- `idx_economic_events_date`
- `idx_economic_events_country`
- `idx_economic_events_importance`
- `idx_economic_events_high_impact`
- `idx_earnings_report_date`
- `idx_earnings_symbol`

数据导入：

- 新增 `data/calendar_ingestion.py`
- 数据来源使用 AlphaVantage events calendar client。
- earnings 数据写入 `reference.earnings_calendar`。
- economic 数据写入 `reference.economic_events`。
- 修复了导入脚本与当前 `metadata.data_sources` 表结构不一致的问题：当前表字段为 `name/type`，不是外部项目中的 `source_name/source_type`。

Scheduler 接入：

- 修改 `data/scheduler.py`
- 启动队列中加入 `data/calendar_ingestion.py`
- 定时任务加入：
  - UTC 06:00 `calendar_ingestion_daily`
  - UTC 18:00 `calendar_ingestion_refresh`

运行结果：

- 手动运行 `docker exec protfolio2-data-1 sh -lc 'cd /app && python data/calendar_ingestion.py'`
- earnings upsert: 6115 rows
- economic upsert: 1 row
- API 验证区间 `2026-05-08` 到 `2026-05-15` 返回 2512 条事件。

### 5.4 Guide 页面补齐

资源来源：

- `task_asset/GUIDE UI`

改动文件：

- `frontend/src/pages/Userguide.js`

处理方式：

- 没有直接替换现有页面。
- 对比当前 Guide 页面和客户给出的 Guide UI。
- 补齐缺失的模块、说明、步骤和结构。
- 优化分区、导航和内容清晰度。
- 保留项目当前视觉体系，不引入运行时 `task_asset/` 依赖。

### 5.5 多语言品牌保护

客户问题：

- 英文中显示 `Safeguard`，切换土耳其语后变成类似 `Protect Artificial Intelligence` 或 `Protect Artificial Intelligence` 的语义翻译。
- 客户要求品牌名必须保持固定。

改动文件：

- `frontend/src/i18n/languagePacks.js`
- `frontend/src/i18n/I18nProvider.jsx`
- `frontend/src/i18n/catalog.json`
- `frontend/src/i18n/locales/ar.js`
- `frontend/src/i18n/locales/de.js`
- `frontend/src/i18n/locales/en.js`
- `frontend/src/i18n/locales/es.js`
- `frontend/src/i18n/locales/pt.js`
- `frontend/src/i18n/locales/ru.js`
- `frontend/src/i18n/locales/tr.js`
- `frontend/src/i18n/locales/zh.js`
- `frontend/src/i18n/locales/createLocalePack.js`
- `frontend/src/i18n/README.md`

具体实现：

- 在 `translateText()` 中增加品牌保护逻辑：文本包含 `SafeCapitAI` 时直接返回原文。
- locale packs 从干净版本恢复后做 UTF-8 安全品牌替换。
- i18n storage key 更新为 `safecapitai_language`。
- 修复之前不安全编码处理造成的潜在乱码。

验证结果：

- 土耳其语环境下品牌仍显示 `SafeCapitAI`。
- 不再出现 `Protect Artificial Intelligence`、`Koruma logosu`、`Güvenli Muhafız` 等错误品牌翻译。

### 5.6 Portfolio 页面饼图和左栏调整

客户要求：

- Portfolio 页面 pie chart section 太小。
- 左侧栏调整大一些，试试 1/4。

改动文件：

- `frontend/src/pages/PortfolioPage.jsx`
- `frontend/src/index.css`

具体实现：

- Portfolio 主布局左侧列改为接近 25% 的桌面宽度。
- React/Tailwind 页面中左栏使用 `minmax(460px,25%)`。
- CSS 中 PortfolioNeo 左列使用 `minmax(380px,25%)`。
- donut/pie 高度和半径放大，例如 `h-72`、更大的 Pie radius。

验证结果：

- `/portfolio` 与 `/portfolio-neo` 在浏览器烟测中可正常进入。
- 左侧栏和饼图区域比原来更明显。

### 5.7 LandingChat_new 与 Footer 整合

资源来源：

- `task_asset/LandingChat_new`
- `task_asset/footer`

改动文件：

- `frontend/src/pages/LandingChat_new.js`
- `frontend/src/components/Footer.js`
- `frontend/src/App.js`

处理方式：

- 没有简单覆盖现有 landing/chat 逻辑。
- 保留现有智能 routing、chat cards、dashboard 入口等逻辑。
- 吸收客户给的新 landing/chat flow 文案、品牌、按钮、资源链接和 footer link block。
- Footer 中新增/修正：
  - Resources
  - Legal Center
  - Terms of Service
  - FAQ
  - Privacy Policy
  - Contact
  - Support 相关入口

### 5.8 QuestionCard 与心理评估后资产选择屏修复

资源来源：

- `task_asset/QuestionCard`

新增/改动文件：

- `frontend/src/components/QuestionCard.js`
- `frontend/src/components/LegalAccessGate.js`

处理目标：

- 修复 12 个问题后出现的股票选择屏幕混乱。
- 将客户提供的 QuestionCard 结构合理接入现有流程。
- 改善问卷卡片、选项、资产选择和继续流程的视觉清晰度。

处理原则：

- 不将 `task_asset/QuestionCard` 作为运行时路径。
- 将代码结构融入现有组件。
- 保持现有 legal/access gate 的业务含义。

### 5.9 Legal / FAQ / Terms / Privacy / Contact 页面整合

资源来源：

- `task_asset/legal-faq-integration-files`
- `task_asset/changed_files`

新增文件：

- `frontend/src/pages/LegalCenterPage.jsx`
- `frontend/src/pages/FAQPage.jsx`
- `frontend/src/pages/ContactUs.jsx`
- `frontend/src/pages/PrivacyPolicy.jsx`
- `frontend/src/config/contactConfig.js`
- `frontend/src/components/ScrollToTop.jsx`

路由接入：

- `/legal`
- `/faq`
- `/privacy-policy`
- `/contact`

改动文件：

- `frontend/src/App.js`
- `frontend/src/components/Footer.js`

具体实现：

- `LegalCenterPage.jsx` 集成 Legal Center，并包含 Terms、Privacy、Risk & Disclaimer、Cookie、Trading Risk、Security Statement 等分区。
- `FAQPage.jsx` 接入 footer FAQ。
- `PrivacyPolicy.jsx` 接入 privacy policy 页面。
- `ContactUs.jsx` 接入 support/contact 页面。
- `contactConfig.js` 统一配置联系邮箱、电话、社交链接、Formspree ID。
- `ScrollToTop.jsx` 保证 public/legal 页面切换时滚动位置正确。
- `App.js` 中 public routes 放行这些页面，避免被 legal access gate 不必要遮挡。

额外修复：

- 清理 Contact、Privacy、Legal 页面中由编码处理导致的 `�`、`锟`、`馃`、`鈥`、`鈹` 等可见乱码。
- 最终 UTF-8/乱码扫描结果：`BAD_COUNT 0`。

## 6. 完整文件变更清单

### 6.1 后端修改文件

- `backend/application/clients/chat_logic.py`
  - 品牌名更新。
  - 聊天流程中旧品牌提示和旧别名修正。

- `backend/application/main.py`
  - API title/描述中的品牌名更新。

- `backend/application/services/messages/module_intelligence.py`
  - 消息智能相关可见品牌/user-agent 文案更新。

- `backend/application/services/messages/service.py`
  - 消息服务层品牌名更新。

- `backend/application/services/news/marketaux.py`
  - News provider user-agent/品牌名更新。

- `backend/application/services/portfolio/service.py`
  - Portfolio service 中品牌相关文案更新。

- `backend/database/schema/create_tables.sql`
  - 新增 `reference.economic_events`。
  - 新增 `reference.earnings_calendar`。

- `backend/database/schema/create_index.sql`
  - 新增 economic 和 earnings calendar 相关索引。

- `backend/database/scripts/data_request.py`
  - 新增 calendar 数据查询函数。
  - 新增 unified calendar events 组装逻辑。

- `backend/presentation/routes.py`
  - 新增 Calendar API。
  - 新增参数解析、日期校验和 event type 过滤。
  - 品牌名更新。

### 6.2 后端新增文件

- `backend/test_calendar_endpoints.py`
  - Calendar endpoint 测试/验证辅助文件。

### 6.3 数据服务修改文件

- `data/scheduler.py`
  - 启动队列加入 calendar ingestion。
  - UTC 06:00 和 UTC 18:00 加入 Calendar 定时刷新。

### 6.4 数据服务新增文件

- `data/calendar_ingestion.py`
  - AlphaVantage earnings/economic calendar 导入。
  - upsert 到 `reference.earnings_calendar` 和 `reference.economic_events`。
  - 兼容当前 `metadata.data_sources(name,type)` 表结构。

### 6.5 前端修改文件

- `frontend/index.html`
  - 页面 title / metadata 品牌更新。

- `frontend/public/index.html`
  - 页面 title / metadata 品牌更新。

- `frontend/src/App.js`
  - 新增 public routes。
  - 接入 `ScrollToTop`。
  - Legal access gate 放行 legal/faq/privacy/contact/admin。
  - 修正 route 顺序。

- `frontend/src/components/Footer.js`
  - SafeCapitAI 品牌更新。
  - 资源链接和 footer legal/support block 整合。

- `frontend/src/components/LegalAccessGate.js`
  - 问卷/资产选择流程整合 QuestionCard。
  - 品牌名更新。

- `frontend/src/components/Navbar.js`
  - 新 logo 和 SafeCapitAI 品牌接入。

- `frontend/src/components/QuestionCard.js`
  - 整合客户提供的问卷卡片结构。
  - 改善心理评估后的资产选择界面。

- `frontend/src/components/payment/AppleGooglePayButton.jsx`
  - 支付默认 label 品牌更新为 `SafeCapitAI Subscription`。
  - 保持原有 emoji/log 不被编码破坏。

- `frontend/src/i18n/I18nProvider.jsx`
  - i18n storage key 更新为 `safecapitai_language`。

- `frontend/src/i18n/README.md`
  - i18n 文档中的品牌名更新。

- `frontend/src/i18n/catalog.json`
  - 品牌名更新。

- `frontend/src/i18n/languagePacks.js`
  - `SafeCapitAI` 品牌保护逻辑。

- `frontend/src/i18n/locales/*.js`
  - 多语言 locale pack 品牌替换和清理。

- `frontend/src/index.css`
  - Portfolio/PortfolioNeo 布局尺寸调整。

- `frontend/src/pages/Calendar.css`
  - Calendar UI 样式接入。

- `frontend/src/pages/CalendarPage.js`
  - Calendar UI 和 API 集成。

- `frontend/src/pages/Checkout.jsx`
  - 品牌更新。

- `frontend/src/pages/LandingChatSmart.js`
  - 品牌更新。

- `frontend/src/pages/LandingChat_new.js`
  - 新 landing/chat flow 内容整合。
  - logo/footer/dashboard/resource/support 文案更新。

- `frontend/src/pages/Login.js`
  - 新 logo 和品牌文案更新。

- `frontend/src/pages/PaymentCancel.jsx`
  - 品牌更新。

- `frontend/src/pages/PortfolioPage.jsx`
  - 左栏/饼图区域放大。

- `frontend/src/pages/Pricing.js`
  - 品牌更新。

- `frontend/src/pages/Signup.js`
  - 品牌更新。

- `frontend/src/pages/Userguide.js`
  - Guide UI 内容补齐和结构重组。

- `frontend/src/services/api.js`
  - 新增 `getCalendarEvents` API 方法。

### 6.6 前端新增文件

- `frontend/src/components/ScrollToTop.jsx`
- `frontend/src/config/contactConfig.js`
- `frontend/src/pages/ContactUs.jsx`
- `frontend/src/pages/FAQPage.jsx`
- `frontend/src/pages/LegalCenterPage.jsx`
- `frontend/src/pages/PrivacyPolicy.jsx`
- `frontend/src/picture/safecapitai-logo-black.png`
- `frontend/src/picture/safecapitai-logo-transparent.png`
- `frontend/src/picture/safecapitai-logo-white.png`
- `frontend/src/picture/safecapitai-mark.png`

## 7. Docker 更新记录

本轮遵守客户要求：没有 force recreate。

### 7.1 前端

执行方式：

- 使用 Docker build 的 `build` target 生成生产静态资源。
- 从临时 build container 拷贝 `/app/dist`。
- 将 dist 内容复制进正在运行的 `protfolio2-frontend-1:/usr/share/nginx/html/`。
- 未重建运行中的前端服务容器。

关键命令：

```powershell
docker build --target build --build-arg VITE_API_BASE=/ -t protfolio2-frontend-build-current ./frontend
docker create --name protfolio2-frontend-build-copy protfolio2-frontend-build-current
docker cp protfolio2-frontend-build-copy:/app/dist/. $env:TEMP/protfolio2-dist-current
docker cp $env:TEMP/protfolio2-dist-current/. protfolio2-frontend-1:/usr/share/nginx/html/
docker rm -f protfolio2-frontend-build-copy
```

结果：

- Vite build 成功。
- 仅有既有 warning：
  - bundle size warning
  - Browserslist data old
  - Dockerfile 中 Stripe publishable key ARG/ENV secret warning

### 7.2 后端

执行方式：

- 将后端变更文件直接复制进 `protfolio2-backend-1`。
- 重启现有 backend 容器。
- 未 force recreate。

同步文件包括：

- `/app/presentation/routes.py`
- `/app/database/scripts/data_request.py`
- `/app/database/schema/create_tables.sql`
- `/app/database/schema/create_index.sql`
- `/app/application/main.py`
- `/app/application/clients/chat_logic.py`
- `/app/application/services/messages/module_intelligence.py`
- `/app/application/services/messages/service.py`
- `/app/application/services/news/marketaux.py`
- `/app/application/services/portfolio/service.py`

结果：

- `protfolio2-backend-1` 重启后 healthy。

### 7.3 数据库

执行方式：

- 在 `protfolio2-db-1` 内执行 schema migration。
- 使用 `CREATE TABLE IF NOT EXISTS` 和 `CREATE INDEX IF NOT EXISTS`。

涉及对象：

- `reference.economic_events`
- `reference.earnings_calendar`
- calendar 相关 indexes。

### 7.4 数据服务

执行方式：

- `data` 目录是 bind mount 到 `protfolio2-data-1:/app/data`。
- 新增 `calendar_ingestion.py` 和修改 `scheduler.py` 后，重启现有 `protfolio2-data-1` 让 scheduler 读取新文件。
- 未 force recreate。

结果：

- `protfolio2-data-1` 重启后正常启动。
- scheduler 已开始启动队列：
  - 日志显示 `Starting scheduler...`
  - 60 秒等待后进入 `=== STARTING UPSEQUENCE EXECUTION ===`
  - 启动队列包含 15 个 jobs，其中包含 `Financial calendar ingestion`。

## 8. 验证记录

### 8.1 编译/构建

前端：

```powershell
docker build --target build --build-arg VITE_API_BASE=/ -t protfolio2-frontend-build-current ./frontend
```

结果：

- `npm run build` 成功。
- Vite build 成功。

后端 Python 编译：

```powershell
python -m py_compile backend/application/main.py backend/application/clients/chat_logic.py backend/presentation/routes.py backend/database/scripts/data_request.py data/calendar_ingestion.py backend/test_calendar_endpoints.py
```

结果：

- 通过，无语法错误。

### 8.2 品牌和乱码扫描

旧品牌扫描：

```powershell
rg -n "Safeguard|SafeGuard|Safe Guard|Protect Artificial Intelligence|Koruma logosu|Yapay zekay|Güvenli Muhafız" frontend/src backend/application backend/presentation data
```

结果：

- 仅剩 `accountSafeguards`、`safeguards` 等普通英文安全/法律语义词，不是品牌名。

编码/乱码扫描：

```powershell
# 扫描 � / 锟 / 馃 / 鈥 / 鈹 等 mojibake token
```

结果：

- `BAD_COUNT 0`

### 8.3 Calendar API 验证

登录测试账号：

- Email: `qzxhugh@gmail.com`
- Username: `qzxhugh`
- Login API: `POST http://localhost:8000/v1/login`

Calendar 查询：

```powershell
GET http://localhost:8000/v1/calendar/events?start_date=2026-05-08&end_date=2026-05-15&event_types=earnings,economic
```

结果：

```json
{
  "login_success": true,
  "username": "qzxhugh",
  "events_count": 2512,
  "first_event_type": "earnings",
  "first_symbol": "AAFRF"
}
```

### 8.4 Calendar 数据导入验证

执行：

```powershell
docker exec protfolio2-data-1 sh -lc 'cd /app && python data/calendar_ingestion.py'
```

结果：

- earnings: 6115 rows
- economic: 1 row
- 数据写入当前 DB。
- 后续 API 能读取这些数据。

### 8.5 Docker 容器状态

验证命令：

```powershell
docker ps --format "table {{.Names}}\t{{.Status}}"
```

关键结果：

- `protfolio2-frontend-1` healthy
- `protfolio2-backend-1` healthy
- `protfolio2-db-1` healthy
- `protfolio2-redis-1` healthy
- `protfolio2-data-1` running

### 8.6 浏览器用户视角验证

使用 Codex in-app Browser 打开 `http://localhost:3000`。

公共页面检查：

- `/`
- `/legal`
- `/faq`
- `/privacy-policy`
- `/contact`

结果：

- 页面非空。
- title 为 `SafeCapitAI - AI Investment Assistant`。
- 页面含 `SafeCapitAI`。
- 页面不含旧品牌 `SafeGuard` / `Safeguard`。
- public 页面最终一轮检查没有相关 console error/warn。

语言检查：

- 切换到土耳其语时品牌仍保留 `SafeCapitAI`。
- 未再出现错误翻译品牌。

登录态页面检查：

- 测试账号 API 登录成功。
- Calendar API 登录态查询成功。
- 此前浏览器中已进入 `/calendar`、`/portfolio`、`/portfolio-neo` 做过烟测。
- 最后一轮内置浏览器在 login email input 上触发工具层输入接口错误，因此没有继续用不安全脚本绕过；用 API 复核登录和 Calendar 链路。

## 9. 已知残余风险与说明

### 9.1 外部 API CORS warning

在此前浏览器验证登录态页面时，console 曾出现既有外部 API warning，例如：

- `ipapi.co/json` CORS
- `api.frankfurter.app` CORS
- 个别 sentiment/reddit/news 外部 fetch warning

这些不是本轮新增的页面结构错误，页面仍能渲染。若客户希望彻底消除 console warning，建议后续将这些第三方 API 通过后端 proxy 统一转发。

### 9.2 Calendar economic 数据量较少

本轮 AlphaVantage economic ingestion 实际写入 1 条 economic 事件。earnings 数据量正常，为 6115 条。后续如果客户希望 economic calendar 更完整，需要确认：

- AlphaVantage 当前 key 的权限/返回范围。
- 是否需要接入额外 economic calendar provider。
- 是否需要导入外部项目中更完整的 mock/static economic 数据。

### 9.3 In-app Browser 登录输入工具限制

最后一轮 public pages 浏览器验证通过，但 in-app Browser 对 login 页 email input 执行 `fill/type` 时触发工具层错误：

```text
Failed to execute 'setRangeText' on 'HTMLInputElement': The input element's type ('email') does not support selection.
```

因此最终没有用脚本注入绕过登录态，而是通过正式 API 登录和 Calendar API 查询复核后端链路。此前浏览器已对登录态页面做过烟测。

## 10. 客户问题/需确认项

截至本轮交付，没有必须明天询问客户才能继续的问题。

可选后续确认项：

- 是否希望 economic calendar 使用更完整的第三方 provider。
- 是否希望把第三方前端 fetch 全部改为后端 proxy，以消除浏览器 CORS warning。
- Footer 中部分社交链接目前使用占位/品牌默认值，客户如有正式 LinkedIn/GitHub/Discord 链接可替换 `frontend/src/config/contactConfig.js`。

## 11. 交付状态

状态：已完成并部署到当前 Docker 运行环境。

部署方式：

- 前端：重新 build 后复制 dist 到运行中 nginx 容器。
- 后端：复制文件到运行中 backend 容器并重启 backend。
- DB：执行增量 schema。
- Data：bind mount 文件已生效，并重启 data 容器读取新 scheduler。

最终验证：

- 前端 build 通过。
- 后端 Python 编译通过。
- Calendar ingestion 成功。
- Calendar API 返回 2512 条事件。
- 公共页面浏览器检查通过。
- 品牌固定和乱码扫描通过。

## 12. 2026-05-09 Follow-up 布局与 Logo 调整

### 12.1 主页 Hero Logo 响应式调整

客户反馈主页 logo 过大、随后希望使用 `transparant.png` 中的 logo+SafeCapitAI 组合，并要求大屏更大、小屏等比例缩小，且首屏 footer 不应冒头。

本轮处理：

- 已将 `task_asset/new_logo/transparant.png` 复制到项目正式资源目录：
  - `frontend/src/picture/safecapitai-logo-combo-transparent.png`
- 运行时代码不直接引用 `task_asset`。
- `frontend/src/pages/LandingChat_new.js` 使用组合 logo 替代原先单独 shield+文字组合。
- hero logo 改为响应式宽度：
  - 小屏约 `82vw`
  - 中大屏约 `68vw`
  - 超大屏约 `48vw`
  - 最大宽度约 `42rem`
- 主页空状态最小高度改为基于 `100dvh` 计算，减少首屏 footer 露出。

同时复用组合 logo 的位置：

- `frontend/src/components/Navbar.js`
- `frontend/src/components/Footer.js`
- `frontend/src/pages/Login.js`
- `frontend/src/pages/LandingChat_new.js`

### 12.2 Portfolio Neo 左侧栏宽度调整

客户连续反馈 `/portfolio-neo` 左侧栏比例：

- 先从约 1/4 调整为约 1/5。
- 后改为固定 `436px`。
- 最终按最新要求改为固定 `366px`。

最终代码位置：

- `frontend/src/index.css`

最终桌面 grid：

```css
.portfolio-neo-workspace.is-left-open.is-right-open {
  grid-template-columns: 366px minmax(0, 1fr) 336px;
}

.portfolio-neo-workspace.is-left-open.is-right-collapsed {
  grid-template-columns: 366px minmax(0, 1fr) 58px;
}
```

### 12.3 Portfolio Neo 横向滚动条处理

客户反馈左侧栏底部有横向滚动条，整个大页面底部也有横向滚动条。

本轮处理：

- `frontend/src/index.css`
  - `.portfolio-neo-shell` 增加 `max-width: 100%`、`overflow-x: clip`。
  - `.portfolio-neo-workspace` 增加 `min-width: 0`、`max-width: 100%`、`overflow-x: clip`。
  - `.portfolio-neo-left-drawer` / `.portfolio-neo-right-drawer` 增加 `overflow-x: hidden`。
  - 桌面 sticky drawer 从 `overflow: auto` 改为 `overflow-x: hidden; overflow-y: auto`。
  - `.portfolio-neo-asset-map` 增加 `overflow: hidden`，避免图形标注撑出左侧栏。
- `frontend/src/pages/PortfolioNeoPage.jsx`
  - loading 状态和正常状态的页面壳层从 `-mx-4` 改为 `mx-0`。
  - 这样避免负横向 margin 把整个页面推出 viewport，消除页面级底部横向滚动条。

### 12.4 Follow-up Docker 部署与验证

部署方式仍遵循客户要求：

- 没有 force recreate。
- 前端重新 build。
- 只把构建后的 dist 复制到运行中的 `protfolio2-frontend-1:/usr/share/nginx/html/`。

验证结果：

- Docker frontend build 通过。
- 运行中 `index.html` 指向最新构建：
  - `assets/index-BJH2II7T.css`
  - `assets/index-_wDxycVr.js`
- 使用 Chrome/Playwright 打开 `http://localhost:3000/portfolio-neo`，通过测试账号进入页面后测量：
  - 页面 `documentElement.scrollWidth = 1440`
  - 页面 `documentElement.clientWidth = 1440`
  - 页面 `body.scrollWidth = 1440`
  - 页面 `body.clientWidth = 1440`
  - `pageHasHorizontalOverflow = false`
  - workspace columns 为 `366px 658px 336px`
  - 左侧栏视觉宽度为 `366px`
  - 左侧栏 `overflow-x = hidden`
  - asset map `scrollWidth = clientWidth = 324`

结论：`/portfolio-neo` 左侧栏已改为 `366px`，左侧栏底部横向滚动条和整个页面底部横向滚动条已隐藏/消除。

## 13. 2026-05-09 Portfolio Neo Stress Drill-down

### 13.1 客户需求

客户要求调整 `/portfolio-neo` 的 `Stress & Tail Risk`：

- 每个 stress 事件原本只是单独横向条目。
- 每个事件需要增加展开按钮。
- 点击后再计算并加载，不拖慢 portfolio 页面首屏。
- 展开后卡片向下延伸，展示事件对整体投资组合的直观影响。
- 需要包括类似左侧栏饼图的事件前后比例变化、亏损栏目、组合曲线/Monte Carlo 未来区间。
- 可能需要入库缓存，避免每次展开重复计算。
- 展开后自动滚动到事件卡片靠近页面顶部的位置。
- 整体需要专业、直观、美观，并通过浏览器实际测试。

### 13.2 后端改动

新增按需 detail API：

- `GET /v1/users/{username}/portfolio/stress/scenarios/{scenario_key}/detail`
- 文件：
  - `backend/presentation/routes.py`
  - `backend/application/services/portfolio/service.py`

接口行为：

- 只有点击展开具体 stress 事件时前端才请求。
- 复用当前 portfolio page 的组合、stress scenario、performance curve 数据。
- 根据 scenario shock 计算：
  - 当前 NAV
  - shock 后 stressed NAV
  - portfolio hit %
  - 每 100,000 USD 的估算亏损
  - 若 static portfolio 有真实当前市值，则返回估算美元亏损
  - 资产级亏损贡献
  - 资产类别 before/after weight drift
  - 主要 damage / protection drivers
  - factor attribution
  - Monte Carlo 未来 60 步区间
  - narrative bullets 和 assumptions

Monte Carlo 逻辑：

- 事件 shock 先一次性作用到当前 NAV。
- 从 shocked NAV 开始模拟未来 60 个 business-day steps。
- 使用最近 reference curve 的 daily return 均值和波动率。
- 根据事件冲击幅度和 scenario 的 implied volatility shift 做 volatility uplift。
- 生成 800 条路径。
- 返回 5/25/50/75/95 percentile interval、mean line、terminal distribution、recovery probability。

缓存：

- 使用现有 `cache.price_snapshot`，不新增表。
- cache key 包含：
  - active portfolio signature
  - lookback days
  - market cache date
  - custom stress scenario set
  - scenario key
  - simulation settings
- `asset_type` 使用 `portfolio_stress`，避免超过现有 `varchar(20)` 长度。
- 验证结果：
  - 同一登录会话第一次请求：`cacheHit=false`
  - 第二次同一 scenario 请求：`cacheHit=true`

### 13.3 前端改动

文件：

- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/index.css`
- `frontend/src/services/portfolioService.js`

新增交互：

- 每个 stress event row 增加 `Expand analysis` / `Hide analysis` 按钮。
- 默认不加载 detail 数据。
- 点击展开时：
  - 设置展开状态。
  - 自动滚动到该事件卡片顶部附近。
  - 如果本地还没有 detail state，则请求后端 detail API。
  - 加载中显示 drill-down loading 状态。
  - 请求成功后缓存到当前 React state，重复展开同一个事件不再重复请求。

新增展开面板内容：

- 顶部 summary：
  - Modeled hit
  - Scenario NAV before -> after
  - Loss per $100k
  - 60d recovery chance
  - Fresh/Cached analysis badge
- `Portfolio mix before / after`
  - 两个 donut pie：事件前与事件后资产类别比例
  - 下方列出每个资产类别 weight drift
- `Monte Carlo interval`
  - 90% interval band
  - median NAV line
  - mean NAV line
  - current NAV reference line
  - terminal 5th/median/95th percentile cards
- `Loss contribution`
  - 展示最大 position-level drag
- `Risk story`
  - 自动生成的投资者可读 bullet
  - factor contribution bars
- Assumptions
  - 说明冲击、模拟和非建议性质

响应式：

- desktop 使用两列 detail grid。
- 窄屏改为单列。
- metric cards、pies、terminal cards 在小屏自动单列。
- 实测移动端无横向溢出。

### 13.4 Docker 部署

部署方式遵循客户要求：

- 没有 force recreate。
- 前端重新 build 后复制 dist 到运行中 nginx 容器：
  - `protfolio2-frontend-1:/usr/share/nginx/html/`
- 后端直接复制文件到运行中 backend 容器：
  - `backend/application/services/portfolio/service.py`
  - `backend/presentation/routes.py`
- 后端通过 `docker restart protfolio2-backend-1` 让新接口生效。

### 13.5 验证

构建与测试：

- 前端 Docker build 通过。
- 后端 Python compile 通过。
- Portfolio 相关 pytest：
  - `backend/test_portfolio_analytics.py`
  - `backend/test_portfolio_service.py`
  - 结果：`15 passed`
- 同步更新了过期 stress scenario test expectation：
  - 当前 stress library 为 6 个 historical/system scenarios，不再是旧的 3 个 generic scenarios。

浏览器 QA：

- Browser 插件连接成功，但表单输入被环境的 virtual clipboard 限制拦截。
- 因此回退到本机 Chrome + Playwright 完成实际浏览器测试。

桌面视口：

- URL：`http://localhost:3000/portfolio-neo`
- viewport：`1440 x 1000`
- 测试路径：
  - 登录测试账号
  - 打开 `/portfolio-neo`
  - 点击 `Stress & Tail Risk`
  - 点击第一个事件 `Expand analysis`
  - 等待 detail API 和面板加载完成
- 结果：
  - detail API status `200`
  - `success=true`
  - scenario：`Russia-Ukraine Invasion`
  - Monte Carlo：`800 paths / 60 steps`
  - 自动滚动后 expanded row top 约 `85px`
  - 页面无横向溢出：`scrollWidth = clientWidth = 1440`
  - 4 个 metric cards 渲染
  - 2 个 before/after pie SVG 渲染
  - 1 个 Monte Carlo cone SVG 渲染
  - 5 条 damage rows 渲染
  - 3 条 assumptions 渲染

移动视口：

- viewport：`390 x 844`
- 结果：
  - detail panel 成功渲染
  - 2 个 pie SVG 渲染
  - 1 个 Monte Carlo cone SVG 渲染
  - 页面无横向溢出：`scrollWidth = clientWidth = 390`

已知 console 残余：

- 浏览器仍出现既有 Reddit fetch `Failed to fetch` 错误。
- 该错误来自页面原有右侧/消息相关外部数据请求，不影响本次 stress drill-down 面板渲染和 detail API。

## 14. `/portfolio-neo` Stress Drill-Down Second Visual Pass

本节记录 2026-05-09 对 stress event 展开面板的第二轮客户反馈修改。

### 14.1 客户反馈

客户希望对已完成的 stress drill-down 做进一步可视化优化：

- `Portfolio mix before / after` 不要使用普通 donut/pie，需要改成左侧栏同款蜘蛛脚标注图。
- `After event shock` 附近增加一个亏损比例展示，使用深色风险风格，避免看起来像传统完整 pie chart。
- 下方列表过于松散，尝试一行放两个卡片。
- Monte Carlo 图不够直观，需要改成 cumulative return 视角，减少纵坐标留白，并体现 stress volatility 的波动区间。
- `5th pct`、`95th pct` 这类标签过于专业，需要换成更直白的表达，或加入 VaR / ES 变化。
- 卡片不需要刻意等高对齐，整体优先紧凑和专业。

### 14.2 后端改动

文件：

- `backend/application/services/portfolio/service.py`

改动：

- Stress detail cache schema 从 `1` 升到 `2`。
  - 目的：避免浏览器/数据库继续命中旧版 detail cache，导致前端拿不到新增 tail metric。
- `_build_stress_monte_carlo(...)` 新增 `tail` 指标：
  - `confidence_pct`
  - `baseline_var_95_pct`
  - `stress_var_95_pct`
  - `baseline_expected_shortfall_95_pct`
  - `stress_expected_shortfall_95_pct`
  - `var_widening_pct`
  - `expected_shortfall_widening_pct`
- VaR / ES 使用当前 reference curve 的日收益均值与波动率估算，再叠加 scenario stress volatility multiplier。
- 保留 lazy-load 和 cache 机制，点击展开前仍不计算 Monte Carlo。

### 14.3 前端改动

文件：

- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/index.css`

新增/调整组件：

- `StressSpiderDonut`
  - 复用原左侧 asset-class mix 的蜘蛛脚视觉语言。
  - 事件前、事件后各一张图。
  - 每个资产类别显示外部连线、名称和权重比例。
  - 增加 active readout，展示当前高亮资产类别、权重和资产数量。
- `StressLossShare`
  - 在 allocation 区域新增深色亏损比例 gauge。
  - 显示 event shock 对组合当前 NAV 的直接亏损比例。
  - 使用 rose/dark 风格，不再像普通 pie chart。
  - 内部使用 25% loss scale，避免 6% 左右的冲击在图上几乎不可见。
- `StressImpactBridge`
  - 新增一条直观路径：`Current NAV -> After event shock -> 60d middle path`。
  - 帮助用户先看懂冲击从哪里开始、模拟中间路径大概落在哪里。
- `StressMonteCarloCone`
  - 从 NAV 区间图改成 cumulative return 图。
  - Y 轴使用数据驱动 domain，减少上下空白。
  - 显示：
    - broad simulated outcome band
    - core path cluster
    - middle cumulative return line
    - average dashed line
  - Tooltip 改成：
    - Bad case
    - Middle path
    - Good case
    - Average path
  - 修复 `-0%` 轴标签，统一显示为 `0%`。

文案/指标调整：

- 原 `5th pct / Median / 95th pct` 改为更直白的：
  - `Bad-case 60d move`
  - `Middle 60d move`
  - `Good-case 60d move`
- 新增 tail-risk 指标卡：
  - `Stress VaR day`
  - `Avg tail day (ES)`
  - `Vol expansion`

紧凑度调整：

- Weight drift list 改成 desktop 两列。
- Loss contribution list 改成 desktop 两列，并增加每个 position 的 contribution bar。
- Risk story bullet 改成 desktop 两列。
- Detail card padding、gap、chart height 收紧。
- 移动端保留单列，避免窄屏横向溢出。

### 14.4 Docker 部署

部署方式仍遵循客户要求：

- 没有 force recreate。
- 后端改动后只复制文件：
  - `backend/application/services/portfolio/service.py`
  - 目标：`protfolio2-backend-1:/app/application/services/portfolio/service.py`
  - 然后执行 `docker restart protfolio2-backend-1`
- 前端重新 Docker build 后只复制 dist 到运行中的 nginx 容器：
  - 目标：`protfolio2-frontend-1:/usr/share/nginx/html/`

### 14.5 验证

构建/静态检查：

- `python -m py_compile backend/application/services/portfolio/service.py backend/presentation/routes.py` 通过。
- `docker build --target build --build-arg VITE_API_BASE=/ -t protfolio2-frontend-build-current ./frontend` 通过。
- `git diff --check` 通过。

浏览器 QA：

- Browser 插件本轮没有暴露可调用 browser tools。
- Playwright package 可用，但 bundled browser binary 缺失，所以使用系统 Chrome：
  - `C:/Program Files/Google/Chrome/Application/chrome.exe`
- 测试账号：
  - `qzxhugh@gmail.com`
  - `Qzx2003`

桌面视口结果：

- URL：`http://localhost:3000/portfolio-neo`
- viewport：`1440 x 980`
- 测试路径：
  - 登录
  - 进入 `/portfolio-neo`
  - 点击 `压力和尾部风险`
  - 点击第一个系统事件 `Expand analysis`
- 结果：
  - detail API status `200`
  - `success=true`
  - 新 cache schema 生效，首次请求 `cacheHit=false`
  - `monte_carlo.tail` 存在
  - spider allocation charts：`2`
  - spider labels：`10`
  - loss gauge 存在
  - impact bridge nodes：`3`
  - terminal labels 正确显示 6 个新指标
  - weight drift list 为两列
  - loss contribution list 为两列
  - risk story 为两列
  - 页面无横向溢出：`scrollWidth = clientWidth = 1440`
  - 当前前端 bundle：`/assets/index-nVeLWFOj.js`

移动视口结果：

- viewport：`390 x 844`
- 结果：
  - 页面无横向溢出：`scrollWidth = clientWidth = 390`
  - spider allocation charts：`2`
  - loss gauge 存在
  - terminal、shift、driver 列表自动变为单列

已知外部请求：

- 页面仍有 `api.frankfurter.app` currency request 的 `net::ERR_FAILED`。
- 这是既有外部汇率请求失败，不影响 `/portfolio-neo` stress detail API、展开面板或本次图表渲染。

### 14.6 Stress Drill-Down Third Visual Pass

本节记录同日根据客户截图继续调整的第三轮修改。

客户反馈：

- 不再需要单独的亏损饼图或 gauge。
- 亏损需要放进右侧 `After event shock` 饼图中，作为 `Loss` 单独切片。
- 右侧饼图需要表达“资产缩水后的剩余比例 + Loss 单列”，而不是重新归一化后的资产比例。
- 饼图不需要点击选择，也不需要下方 active asset readout。
- 右侧 Monte Carlo 区域不能因为左侧图较高而留下大块空白，需要更自然地接上后续模块。

前端改动：

- `StressLossShare` 不再渲染。
- `StressSpiderDonut` 改为非交互式：
  - 移除 hover/select state。
  - 移除饼图下方 active readout。
  - 场景饼图中的 segment 和 label 禁用 pointer interaction。
- `After event shock` 图新增 `Loss` 切片：
  - 资产切片使用 `stressed_weight_pct * stressed_nav / current_nav`。
  - `Loss` 切片使用原 NAV 到 shocked NAV 的缺口。
  - 示例验证值：
    - Crypto `30.0% -> 25.1%`
    - Stocks `30.0% -> 25.5%`
    - Futures `20.0% -> 23.1%`
    - Loss `0.0% -> 6.3%`
- 场景饼图整体略微缩小：
  - donut radius 缩小。
  - SVG viewBox 和 min-height 调整。
  - 保留蜘蛛脚 label，但去掉点击感。
- Detail layout 从普通 grid row 改为两列 column stack：
  - 左列：
    - Portfolio mix before / after
    - Loss contribution
  - 右列：
    - Monte Carlo cumulative return
    - Tail-risk diagnostics
    - Risk story
  - 这样右侧不再等待左侧 row 高度，Monte Carlo 后直接接 Tail-risk diagnostics。
- Monte Carlo 图高度进一步收紧，从 `210` 调到 `190`。
- 新增 `Tail-risk diagnostics` 专业读盘模块：
  - Recovery split after 60d
  - Daily loss threshold：baseline VaR -> stress VaR
  - Average tail day：baseline ES -> stress ES
  - Offset quality：top protection driver
  - Dominant stress channel
  - Stress intensity score

Docker 部署：

- 本轮仅前端改动。
- 没有 force recreate。
- 重新执行 frontend Docker build。
- 只复制 dist 到运行中的 `protfolio2-frontend-1:/usr/share/nginx/html/`。
- 没有重启后端。

验证：

- Frontend Docker build 通过。
- `git diff --check` 通过。
- 浏览器真实登录并展开第一个 stress event 后验证：
  - 当前 bundle：`/assets/index-CH42kMpS.js`
  - 页面无横向溢出：`scrollWidth = clientWidth = 1440`
  - 右侧 after shock 图中 `Loss` label 数量：`1`
  - 单独亏损 gauge：不存在
  - 饼图 active readout：`0`
  - `Tail-risk diagnostics`：存在
  - 移动端仍无横向溢出：`scrollWidth = clientWidth = 390`

### 14.7 Stress Break-Even Markers And Warning Text Pass

本节记录同日继续根据客户反馈完成的第四轮修改。

客户反馈：

- Monte Carlo 图和指标里需要增加两个回本标记：
  - 极端看好 / 好消息刺激路径什么时候回到 `0%`
  - core path 什么时候回到 `0%`
- 删除各模块右上角不必要的标签：
  - `loss is part of post-shock mix`
  - `Cached analysis` / `Fresh analysis`
  - `investor read-through`
  - `plain-English investor read`
- 底部解释文本要根据新功能重写。
- 解释文本要紧接在 `Loss contribution` 下方，不要留空。
- 文本需要加入风险和模拟警示。

前端改动：

- `StressMonteCarloCone` 增加两个 break-even marker：
  - `Good-news +Xd`
    - 使用 optimistic / 95th percentile path 首次回到 `0%` 的天数。
  - `Core +Xd`
    - 使用 core cluster upper path / 75th percentile path 首次回到 `0%` 的天数。
  - 如果 60 天内没有回本，指标卡会显示 `Not within 60d`。
- Chart legend 增加：
  - `Good-news breakeven`
  - `Core breakeven`
- Monte Carlo 指标卡新增：
  - `Good-news breakeven`
  - `Core breakeven`
- 当前测试组合首个压力事件验证值：
  - `Good-news breakeven`: `+6d`
  - `Core breakeven`: `+40d`
- 删除以下 UI 标签：
  - detail header 的 cache badge
  - allocation card 右上角说明
  - diagnostics card 右上角说明
  - risk story card 右上角说明
- 移除旧的底部 assumptions 文本。
- 新增 `Model notes & risk warning`，位置紧接 `Loss contribution` 下方。
- 新解释文本覆盖：
  - after-shock allocation 中 `Loss` 代表损失价值，不是再平衡目标。
  - break-even marker 是模拟阈值，不是确定预测。
  - Monte Carlo、VaR、ES 都是基于近期波动和压力上调的风险估计，不构成投资建议，真实市场可能因为跳空、流动性和新闻时点更差。

Docker 部署：

- 本轮仅前端改动。
- 没有 force recreate。
- 重新执行 frontend Docker build。
- 只复制 dist 到运行中的 `protfolio2-frontend-1:/usr/share/nginx/html/`。
- 后端未重启。

验证：

- Frontend Docker build 通过。
- `git diff --check` 通过。
- 浏览器真实登录并展开第一个 stress event 后验证：
  - 当前 bundle：`/assets/index-CoLWDVUp.js`
  - 页面无横向溢出：`scrollWidth = clientWidth = 1440`
  - 图中存在 marker 文本：
    - `Good-news +6d`
    - `Core +40d`
  - 指标卡存在：
    - `GOOD-NEWS BREAKEVEN +6d`
    - `CORE BREAKEVEN +40d`
  - 已删除指定标签：验证 `hiddenLabelsPresent=false`
  - `Model notes & risk warning` 紧接 `Loss contribution` 下方：
    - loss card bottom: `1196`
    - notes card top: `1206`
  - 移动端仍无横向溢出：`scrollWidth = clientWidth = 390`

### 14.8 Landing Chat Smart Routing And Asset Probe Pass

本节记录 `/landing-chat-smart` 的客户反馈迭代。

客户要求：

- 用户输入非固定规则字符时，先从行情端尝试判断是否是资产，再进入现有资产逻辑。
- 对未在对话树内的资产输入，只做提前搜索和 ticker 确认，不要删除原版的大组合卡片。
- `Best workspace now` 需要包含 Portfolio 和 Market 相关入口。
- 左侧按钮全部放在 `Module signal / Best workspace now` 内，不再单独放在外部。
- 推荐概率用于后台排序，但前端不要在右上角显示。
- 前端最多显示四五个建议卡片，后台对话树和建议池可以更复杂。
- 默认滚动不要停在最底部，而是滚到最新系统回复上方。
- 用户切换页面再回来时保留聊天记录，本地缓存即可。
- 增加清空聊天记录按钮。
- 删除右上角 `DB-first where possible`。

前端改动：

- `frontend/src/components/landing/landingChatRouting.js`
  - 新增 `FLEXIBLE_ASSET_ALIASES`，覆盖更多非固定输入：
    - 非常见美股：`PLTR`, `BRK.B`, `BRK.A`, `RDDT`, `IONQ`, `HOOD`, `SOFI`, `NET`, `DDOG`, `SNOW`, `CRWV`, `NBIS`, `MSTR`, `COIN`, `RKLB`, `SMCI`, `GEV`, `APP`, `CELH`, `CAVA`, `BROS`, `MELI`, `ASML`, `ARM`, `CCJ`, `UEC` 等。
    - 加密货币：`SOL`, `XRP`, `ADA`, `AVAX`, `LINK`, `DOT`, `LTC`, `BCH`, `UNI`, `AAVE`, `NEAR`, `APT`, `SUI`, `PEPE`, `SHIB`, `WIF`。
    - 外汇和商品：`EUR/USD`, `GBP/USD`, `USD/JPY`, `AUD/USD`, `SILVER`, `OIL`, `NATGAS`。
  - `extractPromptCandidates` 支持从自由文本中提取这些别名。
  - `buildSmartWorkspaceCards` 现在最多返回 5 个卡片。
  - Portfolio Workstation 和 Market Shake 会参与左侧推荐队列，而不是作为外部独立按钮。

- `frontend/src/pages/LandingChatSmart.js`
  - 新增 market probe 流程：
    - 对候选 ticker 依次尝试 `stock / crypto / forex / futures` 的行情接口。
    - 行情确认成功后，只把结果作为资产识别，不替代原来的组合卡片。
    - 对 market-probe 确认的资产继续执行 `buildAssetSnapshot`，加载原版 `Price Tape` + `News Outlook` 组合。
    - 如果完整快照失败，才使用 probe 得到的行情数据兜底。
  - 保留原版大组合：
    - 行情价格、24h 范围、RSI、成交量、Open analysis。
    - 相关新闻 outlook、related stories、source mix、Open news。
  - 收窄上下文继承规则：
    - `why / more / news / risk / portfolio / this` 等明确追问才继承上一资产。
    - 类似 `asdjklqwe998` 的乱码不会继承上一轮资产。
  - `Best workspace now` 卡片：
    - 所有入口都放在 `Module signal / Best workspace now` 内。
    - 最多展示 5 个。
    - 内部仍保留 confidence 用于排序和无障碍隐藏信息，视觉上不显示百分比。
  - 删除外部 Portfolio / Market Shake 快捷按钮。
  - 删除 `DB-first where possible`，替换为 `Clear chat`。
  - 新增本地聊天缓存：
    - key: `safecapitai:landing-chat-smart:v2`
    - 缓存最近消息、最后分析资产、分析历史。
    - 页面切换后回到 `/landing-chat-smart` 可恢复聊天记录。
  - 新增清空聊天按钮，清空 UI 状态和 localStorage 缓存。
  - 新增滚动定位：
    - 用户发送后可滚到底部显示 thinking。
    - 系统回复完成后自动滚到最新 assistant bubble 顶部附近。
  - 扩展 follow-up prompt 池：
    - 资产、新闻、社交、政府、日历、组合、市场压力等分支更多。
    - 前端每次最多显示 4 个建议按钮。

Docker 部署：

- 本轮仅前端改动。
- 没有 force recreate。
- 使用 `docker compose build frontend` 验证并生成新版前端镜像。
- 从新版镜像提取 `/usr/share/nginx/html`，复制到运行中的 `protfolio2-frontend-1:/usr/share/nginx/html/`。
- 执行 `nginx -s reload`。
- 后端未改动，未重启。

验证：

- Frontend Docker build 通过。
- 已使用测试账号登录验证：
  - email: `qzxhugh@gmail.com`
  - password: `Qzx2003`
- 浏览器验证用例：
  - `PLTR`
    - 先触发行情端确认 ticker。
    - 原组合卡片存在：`PRICE TAPE` 和 `NEWS OUTLOOK`。
    - 请求包括：
      - `/api/market-summary/technical-indicators?ticker=PLTR&market=stock&days=12`
      - `/api/messages/news?asset=PLTR&asset_type=stock&display_name=Palantir+Technologies&limit=4&auto_refresh=false`
  - `solana risk from social chatter`
    - 识别为 `SOL / crypto`。
    - 原组合卡片存在。
    - Message Intelligence 分支仍可展示 news/social/government。
  - `brk.b`
    - 识别为 `BRK.B / stock`。
    - 原组合卡片存在。
  - `rddt earnings calendar`
    - 识别为 `RDDT / stock`。
    - Primary route 能偏向 Calendar。
    - 原组合卡片存在。
  - `asdjklqwe998`
    - 不再继承上一轮资产。
- 左侧推荐验证：
  - 展示卡片数量：`5`
  - 视觉上无百分比概率。
  - 所有入口都在 `Module signal / Best workspace now` 内。
- 交互验证：
  - `DB-first where possible` 不存在。
  - `Clear chat` 存在。
  - 页面切换后聊天记录可恢复。
  - 点击清空后 assistant message 数量变为 `0`。
  - 最新系统回复滚动定位 delta 为 `0`，能够自动停在回复顶部附近。
