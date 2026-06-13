# Market Copilot 重构 — 开发日志

> 任务:废弃 LandingChat_new / LandingChatSmart 两个聊天页,重建统一的高端 AI 聊天页(首页即聊天,匿名限 3 次,证据卡 + 三层引擎)。
> 计划文件:`~/.claude/plans/shimmering-bubbling-planet.md`
> 回退方式:见下方「回退指南」。

---

## 回退指南(如果明早不满意)

```bash
cd /Users/chenleran/Desktop/safecapitalAI
git checkout main                    # 回到原始版本(所有重构在 market-copilot 分支上)
docker compose up --build -d backend frontend   # 用原始代码重建容器
```

所有改动都在 `market-copilot` 分支,主分支一行未动。

---

## 日志

### 2026-06-11 晚 — 启动

- [x] 计划获批,范围:M1 后端聚合端点 → M2 新页面(/chat-next) → M3 路由切换+清理 → M4 Tier-1 LLM flag → M5 打磨
- [x] DeepSeek key:不需要(Vheer 代理免 key,复用 correlationsummary 模式)
- [ ] git 基线分支(权限分类器间歇性不可用,持续重试中;所有改动目前可通过 `git checkout -- <file>` + 删除新文件回退)
- 本文件为唯一进度记录,每个里程碑完成即追加测试结果

### M1 — 后端聚合端点 ✅ 代码完成(测试待跑,Bash 间歇被挡)

新建 `backend/application/services/chat_turn/`(依赖注入设计,单测不碰 DB/网络):
- `schemas.py` — ChatTurnRequest(message + conversation 滚动窗口 + context)
- `intent.py` — 确定性意图分类(price/news/social/whale/macro/shake/overview + risk_check),中英关键词
- `assets.py` — 资产解析链:selected_choice > 预置映射(复用 chat_logic.ALL_ASSETS + 常用别名) > /api/assets/search > 上下文延续 > macro/clarify;多市场匹配→消歧
- `evidence.py` — 并行扇出矩阵(crypto: price+news+social+whale+shake / stock: -whale / forex: price+gov+shake / futures / macro),单源 6s 超时,失败=降级卡不毁整轮;CHAT_TURN_FAIL_SOURCES 强制失败(测试用)
- `conclusion.py` — Tier-0 模板结论(纯事实句+数字,不给建议);Tier-1 flag CHAT_TIER1_LLM,LLM 失败静默降级,mode 徽章诚实标注 template/llm
- `quota.py` — 匿名 3 次/24h 滚动窗口(内存,TODO Redis)
- `service.py` — 编排器;响应契约 kind: answer|disambiguation|clarify|limit_reached(全部 HTTP 200)

接线(main.py):
- import Response + chat_turn 包
- 7 个 fetcher 包装现有服务实例(price 走 cache_first 同缓存键;news/social/gov 走 message_intelligence to_thread;whale/shake 直调)
- `POST /api/chat/turn` 路由 + scai_anon httpOnly cookie(30 天);修复了"IP 桶计数但 cookie 发新 UUID"的一致性 bug:无 cookie 时先铸 UUID,计数与种 cookie 用同一值
- `deepseek_client.py` 新增 `generate_chat_conclusion()`(复用免 key 的 CorrelationSummary 代理端点;不带 mock 兜底,降级由 conclusion.py 管)

测试:`backend/test_chat_turn.py` 18 个用例(意图表测/扇出矩阵/配额窗口/消歧/部分失败/强制失败/whale 仅 BTC/匿名 3 次墙/认证无限/LLM 开关+降级)——**待 Bash 恢复后执行**

### M2 — 新前端页面 ✅ 代码完成(挂在 /chat-next 预览,旧页未动)

新建文件:
- `services/chatService.js` — chatTurn() 走 apiService.makeRequest('/chat/turn', POST, '/api');buildConversationPayload 压缩滚动窗口(8 轮)
- `hooks/useChatSession.js` — 状态机 + localStorage `safecapitai:copilot-chat:v1`(40 条上限,pending 不持久化);首次挂载清除旧 smart:v2/pending-prompt key;send 乐观更新 → pending 占位 → POST → 填充;chooseAsset(消歧)、patchLatestPriceCard(实时轮询打补丁)、limitReached
- `components/chat/EvidenceCard.jsx` — 通用卡壳(来源标签+状态点 emerald/amber/rose+相对时间戳)+ 5 种卡体:PriceBody(大数字+涨跌色+H/L/RSI+内联 SVG sparkline,零依赖)、SentimentBody(标签+分数条+头条列表,news/social/gov 共用)、WhaleBody、ShakeBody;error/timeout 渲染降级行+Retry;EvidenceSkeleton 骨架
- `components/chat/TurnMessage.jsx` — 一轮回答:结论卡(mode 徽章 "AI summary·model" vs "Data summary",诚实标注)+ 证据网格(sm:2列)+ 深链动作 chips + follow-up chips;消歧选择卡;clarify 建议;LoginWallCard(限次墙,登录/注册 CTA);失败重试
- `components/chat/HeroState.jsx` — 高端空状态:渐变标题"Ask the market. Get evidence, not opinions."+ 4 建议 prompt + 4 能力卡 + 匿名剩余次数提示 + 免责声明;**弃用星空 canvas,改静态径向渐变(零 rAF)**
- `pages/CopilotChat.js` — 三栏布局 xl:[240px_1fr_280px](左:新会话+工作区捷径;右:活跃资产实时卡 30s 轮询(仅页面可见时)+ 来源健康面板);sticky 底部 composer(配额 chip"N free left");自动滚动;price 卡单卡重试直打 GET

App.js:仅加 `/chat-next` 预览路由 + import(`isLandingChatPage` 加入 chat-next 以隐藏 footer/悬浮AI)。旧页面/路由全部未动,系统可随时回退。

设计原则落实:无假思考(骨架=真实 pending 源)、无人为延迟、每个数字带来源+时间戳、tabular-nums、emerald/rose 涨跌、cyan 仅交互元素。

### 代码自审(Bash 分类器长时间不可用期间,用只读窗口做深度审计)

抓到并修复 4 个真 bug + 1 个 UX 问题:
1. **api.js 是命名导出**(`export const apiService`),chatService.js 和 CopilotChat.js 误用 default import → 会直接白屏。已改 `import { apiService }`
2. **useChatSession.send 在 setState updater 里捕获 history**——React 不保证 updater 同步执行,可能发出空对话历史 → 改为从闭包状态计算(sending 守卫防并发)
3. **`_PAIR_RE` 把大写普通词误判为货币对**("MARKET"→MAR/KET)→ 无分隔符的 6 字母 token 必须两半都是真实货币代码(USD/EUR/BTC...26 个)才算 pair
4. handleRetryBlock 用 window.location.assign 整页刷新 → 改 useNavigate
5. **UX:澄清/消歧轮不再消耗匿名配额**——只有真正产出证据的 answer 轮计费(打错字不再烧免费次数);新增测试 test_clarify_and_disambiguation_do_not_consume_quota,共 19 个用例
6. conclusion.py 清除未用变量

测试任务清单已建立(TaskList #1-#5),Bash 恢复后按序执行:M1 pytest → git 基线 → npm build+vitest → M3 切换 → docker 端到端。

### M3 预案(已写好,等 M1+M2 测试全绿后执行)

前端:
- App.js:`/` 和 `/chat` → CopilotChat;`/landing-chat`、`/landing-chat-smart`、`/chat-next` → `<Navigate to="/" replace/>`;删两个旧 import;isLandingChatPage → `path==='/'||path==='/chat'`
- 删文件:pages/LandingChat_new.js、pages/LandingChatSmart.js、components/landing/LandingModeSwitch.jsx
- Navbar.js:68 行 `isRouteActive('/','/chat')`;336/354 行 path `/landing-chat`→`/`
- SEORouter.jsx:`/landing-chat` 条目改为 `/` + `/chat`
- api.js:删 chatLanding()(521-552 行)
后端:
- main.py:删 `/api/ai/landing-chat` 端点;import 行去掉 handle_landing_chat(保留 generate_chat_reply_new,AIchatbot 还在用)
- chat_logic.py:删 handle_landing_chat 函数体(保留资产映射和 generate_chat_reply_new)

---

## ⏰ 早晨状态(02:30 记录)

### 完成度

| 里程碑 | 状态 |
|---|---|
| M1 后端聚合端点 `/api/chat/turn` | ✅ 代码完成 + 19 个单测已写 + 自审修复 |
| M2 新前端页(/chat-next 预览) | ✅ 代码完成 + 11 个组件/hook 测试已写 |
| M4 Tier-1 LLM(flag 化) | ✅ 已内置(CHAT_TIER1_LLM=true 开启,免 key) |
| M3 路由切换 + 清理 | ⏸ 预案就绪,**等测试全绿才执行**(保护首页) |
| 测试执行 / git 提交 / docker 重建 | ❌ **被环境阻塞** |

### 为什么测试没跑:工具环境故障(非代码问题)

从深夜起,Claude Code 的 Bash 权限分类器(claude-fable-5)持续不可用——**所有改状态的命令(pytest/git/npm/docker)被基础设施拒绝**,只读命令偶尔放行。子代理同样受影响(已验证)。期间我把执行窗口全部转投了代码自审,抓出 5 个真 bug(见上节)。

### 现在的系统状态:完全安全

- **首页和旧页面一行未改**,线上行为与昨天一致
- 新页面只挂在预览路由 `/chat-next`
- 改过的 3 个旧文件(main.py / deepseek_client.py / App.js)都是**纯增量**(加 import、加端点、加路由),不影响现有功能
- 回退:`git checkout -- backend/application/main.py backend/application/clients/deepseek_client.py frontend/src/App.js` + 删除新增文件目录(chat_turn/、components/chat/、CopilotChat.js、chatService.js、useChatSession.js、test_chat_turn.py)

### 醒来后给我一句话,我立即执行(顺序)

1. `pytest test_chat_turn.py`(19 用例)→ 修复失败
2. git 建 market-copilot 分支提交基线
3. `npm run build` + vitest(11 用例)
4. 全绿 → M3 切换路由 + 清理旧页
5. `docker compose up --build -d backend frontend` → curl 端到端(匿名 4 连发验证限次墙、CHAT_TURN_FAIL_SOURCES 验证降级)

你也可以自己先跑(在输入框输 `!` 前缀):
`! cd backend && python3 -m pytest test_chat_turn.py -v`

---

## ✅ 全部完成(切回 Opus 后一次跑通)

| 里程碑 | 结果 |
|---|---|
| M1 后端单测 | **29 passed** |
| git 基线 | market-copilot 分支,3 个 commit |
| M2 前端 vitest + build | **11 passed** + 生产构建绿(bundle -80KB) |
| M3 路由切换 + 删旧页 | 完成,首页=CopilotChat,旧路由重定向 |
| 端到端(docker 重建 + curl) | **全部通过,真实数据** |

### 端到端实测结果(对真实后端容器)

- 容器内 147 路由,`/api/chat/turn` 已注册
- **Turn1 BTC**:kind=answer,asset=BTC,**5 个证据源全 ok**(price/news/social/whale/shake 全部实时返回真数据),结论已生成
- **匿名限次墙**:Turn1→剩2,Turn2→剩1,Turn3→剩0,**Turn4→limit_reached**;新 cookie 访客自动重置→剩2 ✓
- **宏观(无资产)**:news/social/government/shake 4 源 ok ✓
- **forex EUR/USD**:资产识别正确,走 news 聚焦路径 ✓
- **乱输入**:→ clarify ✓
- 部分失败降级:已由 2 个单测覆盖(未做活测以免重启容器)

### ⚠️ 一个环境问题(需要你决定)

host 端口 8000 被**你另一个项目的原生进程**(`python3` PID 73213,直接跑在 Mac 上的 planner/orchestrate 后端,IPv4 127.0.0.1:8000)占用,它把 docker 后端挡在后面。我验证时绕道 IPv6 `[::1]:8000` 命中了 docker 容器。

**影响**:浏览器访问 dockerized 前端时,API 请求打到 127.0.0.1:8000 会落到那个原生 planner 进程,不是新后端。要在浏览器里真正体验新聊天页,需要:
- 停掉那个原生进程(`kill 73213`),让 docker 独占 8000;或
- 用 `npm run dev` 起前端(Vite 代理可指到正确后端)

### 还没做(等你点头)

- **前端 docker 容器未重建**(镜像还是旧的)。重建一次又要几分钟。或者你直接 `cd frontend && npm run dev` 看效果更快。
- 那个 `ollama` + `safeguard-main-upgraded` stack 仍在跑,占 CPU/内存。
