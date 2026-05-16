# Week 7-8 个人贡献工作记录

## 文档说明

这份文档总结了我在 Week 7 到 Week 8 期间完成的五个核心功能模块工作，分别是：

1. 解决邮箱没有收到验证码的问题
2. 完善 `Edit Allocation` 功能并修复对应部分的交互与稳定性问题
3. 导航栏高亮显示与颜色统一
4. `Performance & Drivers` 功能完善
5. `Stress & Tail Risk` 自定义压力测试场景全链路扩展

本文重点回答四个问题：

1. 做了什么
2. 为什么做这些，以及这些修改带来了什么好处
3. 具体是怎么做的
4. 后续还可以有哪些进一步改进

其中，第五部分 `Stress & Tail Risk` 会额外详细写出场景测算中每个量化结果的计算逻辑与数学公式，尤其包括：

- 每个场景下 `confidence` 是如何得到的
- `Factor Attribution` 是如何对单个资产与整个组合逐步计算出来的
- `Top damage`、`Top protection`、`estimated impact` 是如何从底层权重与冲击参数推导出来的

---

## 第一部分：解决邮箱没有收到验证码的问题

### 1. 做了什么

这一部分我主要完成了两类修复：

1. 修复注册和登录流程中验证码邮件无法正常使用的问题。
2. 补上了开发模式与真实邮件模式之间的兜底逻辑，避免前端页面在邮件无法发送时直接卡死。

对应改动主要涉及：

- `.env`
- `backend/application/services/otp_service.py`
- `frontend/src/pages/Signup.js`
- `frontend/src/pages/Login.js`

我最终实现的效果是：

- 正常环境下，验证码会按真实邮件发送流程工作。
- 如果后端处于 `OTP_DEV_MODE`，前端也不会“黑盒失败”，而是能够识别并展示 `dev_otp`。
- 用户在注册和登录阶段都能明确知道当前验证码是通过邮件发送，还是进入了开发模式兜底。

### 2. 为什么要做这些，这些修改有什么好处

这个问题看起来只是“收不到邮件”，但实际上它影响的是整个系统最前面的用户入口。

如果注册阶段就失败，会带来几个直接问题：

1. 新用户无法创建账号，项目最基本的 onboarding 流程被中断。
2. 前端报错信息会让用户误以为系统逻辑坏了，而不是单纯的邮件链路异常。
3. 在开发环境下，如果后端已经生成了 OTP 但前端不展示，测试人员会陷入“验证码其实存在，但用户看不到”的假失败状态。

修复后的好处主要有：

- 提升注册与登录链路的可用性。
- 明确区分“真实邮件模式”和“开发模式”。
- 降低调试成本，避免因为环境变量设置问题误判为业务逻辑错误。
- 提升用户体验，因为前端能够反馈更准确的状态和错误信息。

### 3. 怎么做的

#### 3.1 后端问题定位

后端 OTP 逻辑中，`backend/application/services/otp_service.py` 会读取环境变量 `OTP_DEV_MODE`。

它的逻辑是：

- 如果 `OTP_DEV_MODE=true`，后端会生成验证码，但不会真正走 SMTP 发邮件。
- 后端只会返回一个开发模式专用的 `dev_otp`。
- 如果前端没有把这个 `dev_otp` 展示出来，用户就会出现“邮箱没有收到验证码，但页面又要求输入验证码”的卡死状态。

我检查后发现 `.env` 中 `OTP_DEV_MODE` 被开启过，因此本地环境虽然生成了 OTP，但并没有真正发出邮件。

#### 3.2 环境配置修复

我把 `.env` 中的 `OTP_DEV_MODE` 恢复为 `false`，让默认行为回到真实邮件发送模式。

这一步的作用是：

- 对用户正常注册场景，优先保证真实邮件可达。
- 避免开发配置被误带入本地集成环境。

#### 3.3 前端兜底逻辑修复

在 `frontend/src/pages/Signup.js` 和 `frontend/src/pages/Login.js` 中，我补强了发送验证码后的结果处理逻辑。

核心处理流程可以表示为：

```text
发送验证码请求
-> 后端返回 success
-> 判断是否包含 dev_otp
   -> 如果包含 dev_otp：前端直接显示开发验证码，并给出 dev mode 提示
   -> 如果不包含 dev_otp：前端显示“验证码已发送”的正常提示
-> 如果失败：根据错误类型提示是邮箱格式错误、SMTP 不可用，还是其他异常
```

对应代码逻辑包括：

- `Signup.js` 中 `handleSendCode()`
- `Login.js` 中 `handleSendCode()`

我还保留了这类异常提示：

- `Email delivery unavailable (SMTP blocked)`

这样当 SMTP 被限制时，页面不会只抛一个模糊的 HTTP 错误，而是能提示当前问题到底出在邮件投递上。

### 4. 后续还有哪些改进

后续还可以继续做以下增强：

1. 增加 SMTP 健康检查页，在后台直接显示当前邮件服务可用性。
2. 增加 OTP resend countdown，避免用户短时间内重复点击发送。
3. 增加发送频率限制与 IP/邮箱级 rate limit。
4. 增加异步邮件队列与日志追踪，便于定位邮件服务商退信问题。
5. 优化邮件模板，让验证码邮件在视觉和品牌上更统一。

---

## 第二部分：完善 Edit Allocation 功能并修复对应部分的 bug

### 1. 做了什么

这一部分是本轮工作里改动最多的前端功能模块之一，最终我把原本比较静态、受限且交互不顺畅的 `Edit Allocation`，升级成了一个更完整的 `Allocation Studio`。

我完成的核心改动包括：

1. 把原来的手动输入权重，升级成滑块式动态调整。
2. 增加 `-5% / -1% / +1% / +5%` 快捷微调按钮。
3. 增加总权重进度显示与 `Normalize to 100%` 功能。
4. 支持用户在编辑器中新增资产，而不是只能操作注册时默认选择的资产。
5. 支持移除已有资产，并保证移除后保存，再次进入编辑器时不会自动回流。
6. 支持按 `All / Stock / Crypto / Forex / Futures` 分类浏览资产。
7. 支持搜索真实资产并加入配置，不再允许搜索结果出现不存在的“伪资产”。
8. 修复勾选与取消勾选后无法恢复权重的问题。
9. 修复卡片内资产信息与权重控制重叠的问题，把布局改成上下双层结构。
10. 修复分类悬浮面板超出屏幕、鼠标移开后立即消失的问题，使其能稳定停留在编辑器内。

这一部分的核心文件是：

- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`
- `frontend/src/components/portfolio/PortfolioEditorSheet.test.jsx`
- `frontend/src/services/portfolioService.js`

### 2. 为什么要做这些，这些修改有什么好处

原来的 `Edit Allocation` 存在几个明显短板：

1. 权重依赖手动输入，操作效率低，体验差。
2. 资产集合基本被默认列表锁死，用户无法真正构造自己的组合。
3. 交互细节不稳定，例如取消勾选后无法恢复、移除后再次自动出现、分类下拉停不住等。
4. 布局信息密度过高，用户在同一块区域里同时看资产信息和调整控件，容易混淆。

这些问题的共同后果是：

- 用户以为自己在“编辑组合”，实际上只是“在一个受限表单里做少量改动”。
- 组合配置保存后的结果不可信，因为移除的资产会回来。
- 页面可用性不高，尤其是在多资产组合中操作会非常痛苦。

这次改完后的好处主要有：

- 编辑效率更高，滑块比手输百分比更适合频繁调权重。
- 用户可以真正定义自己的资产池，而不是被默认资产列表限制。
- 操作逻辑更符合直觉，移除就是移除，取消后可以恢复，保存后状态一致。
- 视觉分区更清楚，“资产选择”和“权重控制”不再互相打架。

### 3. 怎么做的

#### 3.1 权重编辑方式从手动输入改成滑块模式

在 `PortfolioEditorSheet.jsx` 中，我把每个资产的权重编辑器改成：

- 一个 `range slider`
- 四个快捷微调按钮
- 顶部权重显示标签

权重值会通过 `setWeight()` 和 `adjustWeight()` 统一管理。

核心逻辑是：

```text
当前权重 currentWeight
-> 拖动 slider 时，调用 setWeight(key, value)
-> 点击快捷按钮时，调用 adjustWeight(key, delta)
-> 所有结果都经过 clampWeight() 限制在 [0, 100]
```

即：

```text
new_weight = clamp(old_weight + delta, 0, 100)
```

这样能保证用户不可能把单个资产权重改成负数，也不可能超过 100%。

#### 3.2 增加总权重检查与一键归一化

我新增了 `Weight Check` 区块，显示当前组合草稿总权重 `totalWeight`。

总权重计算公式为：

```text
totalWeight = Σ weight_i
```

其中 `weight_i` 是所有当前 draft 资产的百分比权重。

同时新增 `Normalize to 100%`：

对于所有当前激活资产，若其总和为 `activeTotal`，则归一化后的新权重为：

```text
weight_i' = (weight_i / activeTotal) × 100
```

最后一个资产会用 `100 - already_assigned` 进行收尾，避免由于浮点数四舍五入造成总和不等于 100。

#### 3.3 增加 Equal Weight Active

我还增加了等权按钮 `Equal Weight Active`。

其逻辑为：

如果当前激活资产数量为 `n`，则每个激活资产权重设为：

```text
equal_weight = 100 / n
```

这个功能适合在新增多个资产后快速生成一个可运行的初始组合。

#### 3.4 支持新增资产与移除资产

我把 `Edit Allocation` 从“只能编辑现有 holdings”改成了“允许增删 holdings”。

新增资产的流程是：

```text
用户搜索或从分类 catalog 里选择资产
-> handleAddAsset(asset)
-> 资产被加入 draftAssets
-> 系统为它分配 starterWeight（默认 5%）
-> 用户再继续微调
```

具体默认起始权重为：

```text
starterWeight = lastActiveWeights[key] if exists else 5
```

移除资产的流程是：

```text
点击 Remove
-> handleRemoveAsset(asset)
-> 从 draftAssets 中删除
-> 同时从 draftWeights 中删除
-> 同时从 lastActiveWeights 中删除
```

这样一来，资产一旦移除并保存，就不会再因为旧状态缓存而自动回流。

#### 3.5 解决“取消勾选后无法再次恢复”的问题

这是一个很典型的状态管理 bug。

原来的问题是：

- 取消勾选会把当前资产权重清零。
- 但重新勾选时，没有地方知道这个资产之前是多少。

我为此新增了 `lastActiveWeights` 状态。

逻辑是：

1. 当资产被取消勾选时，如果它原先权重大于 0，就先把这个权重保存到 `lastActiveWeights[key]`。
2. 当资产被重新勾选时，优先恢复 `lastActiveWeights[key]`。
3. 如果没有历史值，就恢复默认 `5%`。

公式表示为：

```text
if uncheck and currentWeight > 0:
    lastActiveWeights[key] = currentWeight
    draftWeights[key] = 0

if re-check:
    restoredWeight = lastActiveWeights[key] if exists else 5
    draftWeights[key] = restoredWeight
```

这样用户就能自然地“临时关闭一个资产，再打开它”，而不是每次都从零重新配置。

#### 3.6 搜索只允许真实资产，不允许伪结果

我把搜索逻辑收紧为“只从真实资产宇宙里返回结果”，不再允许任意乱码也能返回一条看似合法的资产。

当前资产宇宙由这些来源合并得到：

- `catalogAssets`
- `draftAssets`
- `portfolio.available_assets`
- `portfolio.holdings`

然后通过 `dedupeAssets()` 做去重，再由 `assetMatchesQuery()` 做匹配。

这样带来的效果是：

- 搜索结果只能来自系统已知资产集合。
- 不存在的 asset 不会被加入组合。
- 搜索结果与分类 catalog 保持同一资产源。

#### 3.7 增加分类 catalog 面板，并修复悬浮面板问题

我增加了按资产类别查看所有可选资产的功能：

- `All Assets`
- `Stock`
- `Crypto`
- `Forex`
- `Futures`

并且把原先容易超出屏幕、鼠标一移开就消失的悬浮层，改成固定渲染在 `Allocation Studio` 区块内部的 catalog panel。

这一步的好处是：

- 面板宽度被控制在编辑器内部，不再溢出屏幕。
- 用户可以先 hover 或 click 选中类别，再把鼠标移动到下方列表中稳定点击 `Add`。
- 整体交互从“飘来飘去的 tooltip”变成了“稳定存在的资产选择面板”。

#### 3.8 调整每个资产卡片的布局结构

我把资产卡片拆成上下两层：

上半部分只负责：

- 勾选状态
- 资产名称
- 资产类别
- 当前百分比
- 移除按钮

下半部分只负责：

- `Weight Controls`
- 滑块
- 快捷按钮

也就是把“资产选择”和“权重调整”分离成两个视觉层级，避免重叠和信息干扰。

### 4. 后续还有哪些改进

后续这个模块还可以继续做：

1. 真正的 rebalance 模式，即拖动一个资产时其他资产自动联动，始终保证总权重为 100%。
2. 支持拖拽排序，让用户自定义资产显示顺序。
3. 支持“最近使用资产”“常用资产”或“推荐资产”。
4. 支持把新加入的资产一键同步到 watchlist。
5. 增加服务器端权重校验，避免前端状态异常时保存出非法组合。
6. 增加行业、地区、资产类别的约束提示，帮助用户避免过度集中。

---

## 第三部分：导航栏高亮显示与颜色统一

### 1. 做了什么

这一部分我主要完成了两个视觉与交互层面的增强：

1. 为顶部主导航栏增加“当前页面高亮”能力。
2. 统一了 `Chat`、`Guide`、`Pricing` 与其他导航按钮的颜色体系，消除不一致的视觉风格。

核心文件是：

- `frontend/src/components/Navbar.js`

最终效果是：

- 用户点击进入不同页面后，当前页面所在导航项会明显高亮。
- 所有导航入口默认状态颜色统一，只有当前页会显示特殊激活样式。
- 顶部导航的可辨识度和一致性明显提升。

### 2. 为什么要做这些，这些修改有什么好处

原来的导航栏有两个问题：

1. 用户点击前后颜色差异不明显，不容易知道自己当前在哪个模块。
2. `Chat`、`Guide`、`Pricing` 这些入口颜色和其他导航不统一，看起来像不同来源的组件拼在一起。

这类问题虽然不是功能性 bug，但它会直接影响可用性：

- 用户会迷失在多页面系统里，不知道当前上下文。
- 整个产品显得不够统一，降低专业感。
- 页面切换后的反馈不足，交互显得“没有被系统识别”。

修复后的好处是：

- 当前页面一眼可见。
- 产品视觉语言更统一。
- 用户在 `Dashboard / Portfolio / Messages / Government` 等页面切换时更有方向感。

### 3. 怎么做的

#### 3.1 基于当前路由做 active 判断

我在 `Navbar.js` 中引入了 `useLocation()`，并通过 `location.pathname` 获取当前页面路径。

然后增加了一个统一的判断函数：

```text
isRouteActive(...routes)
```

其逻辑是：

- 若当前路径与给定路由完全匹配，则返回 `true`
- 或者当前路径以某个路由前缀开头，也返回 `true`

即：

```text
active(route) = [ currentPath == route ] OR [ currentPath startsWith route + "/" ]
```

然后我把这些判断汇总成：

- `navActiveState.chat`
- `navActiveState.guide`
- `navActiveState.pricing`
- `navActiveState.calendar`
- `navActiveState.dashboard`
- `navActiveState.portfolio`
- `navActiveState.marketShake`
- `navActiveState.messages`
- `navActiveState.government`

#### 3.2 抽象统一的导航按钮样式

我新增了：

```text
getNavButtonClass({ active, mobile, extra })
```

这样所有导航按钮都走同一套样式生成逻辑。

它的规则是：

- 默认态：统一使用同一套深色背景、边框、hover 反馈。
- 激活态：使用渐变背景、亮色边框、白色文字和阴影。

也就是说，视觉上只保留“一类特殊状态”：当前页。

这一步避免了过去那种：

- 有的按钮天生偏紫
- 有的按钮偏灰
- 看不出到底谁是“被选中”

#### 3.3 统一 `Chat / Guide / Pricing` 的默认配色

我把 `Chat`、`Guide`、`Pricing` 这些原本与其他主导航不一致的颜色样式收口到和其余导航完全相同的体系中。

最终原则是：

- 默认态全部统一
- 当前页高亮
- hover 态统一

### 4. 后续还有哪些改进

这个模块后续可以继续优化：

1. 给当前导航增加更明显的图标或下划线辅助。
2. 增加 breadcrumb，帮助用户理解更深层路径。
3. 把导航状态抽成单独的配置表，避免路由增加后手动维护分散。
4. 增强无障碍支持，例如更明确的键盘 focus 样式和 `aria-current` 说明。
5. 在移动端进一步优化折叠菜单中的激活态展示。

---

## 第四部分：Performance & Drivers 功能完善

### 1. 做了什么

这一部分我主要对 `Portfolio` 页面中的 `Performance & Drivers` 做了两类增强：

1. 图表信息量增强。
2. 页面内部页签的视觉强调与交互状态增强。

在图表层面，我做了这些改动：

- 在原有 NAV 曲线基础上，新增 `Daily Return` 柱状图。
- 支持三种视图模式切换：
  - `Both`
  - `Curve`
  - `Daily Return`
- 保留原有 `Show Drawdown` 逻辑，并与视图模式做兼容处理。
- 增加更清晰的 hover 样式与 tooltip。
- 增加曲线 / 柱状图的图例提示与基准线。

在页签层面，我做了这些改动：

- 让 `Overview`、`Performance & Drivers`、`Risk Structure`、`Stress & Tail Risk`、`Optimization & Commentary` 这些页签看起来更像“标题导航”，而不是普通文字。
- 点击哪个 tab，哪个会明显高亮。

核心文件主要是：

- `frontend/src/pages/PortfolioPage.jsx`
- `frontend/src/pages/__tests__/PortfolioPage.test.jsx`

### 2. 为什么要做这些，这些修改有什么好处

原来的 `Performance & Drivers` 有两个问题：

1. 只有一条 NAV 曲线，信息比较单薄，用户看不到短期日度波动节奏。
2. 页面页签的标题样式不够突出，切换不同模块时视觉反馈偏弱。

只有 NAV 曲线时，用户只能看到“结果曲线”，但看不到“每天怎么波动”。
而加入 `Daily Return` 柱状图后，用户可以同时看到：

- 组合累计路径
- 每天涨跌方向
- 波动强弱
- 某个异常日期是趋势拐点，还是单日冲击

页签高亮增强的好处则是：

- 当前模块更清楚
- 页面结构层次更分明
- `Portfolio` 这个多分区页面的导航成本更低

### 3. 怎么做的

#### 3.1 把单一曲线图改成组合图

我把原来单一的面积图改成了 `ComposedChart`。

现在同一张图中可以包含：

- NAV / Drawdown 曲线
- Daily Return 柱状图
- 0% 日收益基准线

这样图表从“单指标展示”升级成了“多指标联动展示”。

#### 3.2 增加视图模式切换

我增加了 `PERFORMANCE_VIEW_OPTIONS` 对应的模式按钮。

现在用户可以切换：

1. `Both`：同时看 NAV 曲线和日收益柱状图
2. `Curve`：只看曲线
3. `Daily Return`：只看日收益柱状图

这里的好处是：

- 不同用户可以按自己的分析习惯切换视角
- 既保留信息完整性，也避免信息过载

#### 3.3 保留并兼容 Drawdown 模式

原本就有 `Show Drawdown`。

我保留了这个能力，但做了兼容限制：

- 当用户处于 `Daily Return` 单独视图时，`Show Drawdown` 会自动禁用
- 因为此时图上没有 NAV / Drawdown 曲线，继续显示该按钮会产生语义冲突

这一步的目的，是让交互逻辑保持自洽。

#### 3.4 增强 tooltip 与 hover 反馈

我补上了更丰富的 tooltip，让用户 hover 到某一天时，可以同时看到：

- 日期
- 当前 NAV 或 Drawdown 值
- 当天 Daily Return

这样图表不再只是“能看轮廓”，而是“能读数值”。

#### 3.5 强化 Portfolio 内部 tab 的视觉层级

我对 `PortfolioPage.jsx` 中的 `TabsList` 和 `TabsTrigger` 做了样式重构：

- 提高字号
- 加粗字重
- 增加激活态渐变背景与阴影
- 让 hover 和 active 状态差异更明显

最终效果是：

- 页签更像真正的模块标题
- 当前模块一眼可见

### 4. 后续还有哪些改进

后续 `Performance & Drivers` 还可以继续增强：

1. 增加 benchmark overlay，例如与 `SPY`、`BTC`、`60/40` 组合对比。
2. 增加 rolling volatility、rolling Sharpe 等动态指标图。
3. 增加单资产贡献分解，让用户看到当日回报主要由谁贡献。
4. 支持图表导出 PNG / CSV。
5. 增加 brush / zoom 区间选择，提升长时间序列的可读性。

---

## 第五部分：Stress & Tail Risk 自定义压力测试场景全链路扩展

### 1. 做了什么

这一部分是本轮最完整、最系统的一项功能扩展。

在保留原有 3 个固定系统场景不变的前提下，我新增了一整套用户自定义压力测试场景链路，具体包括：

1. 前端新增 `Scenario Studio` 自定义场景录入面板。
2. 支持用户输入场景名称和场景叙事描述。
3. 支持用户自定义填写全量风险因子：
   - Equity Market Move
   - Implied Volatility Shift
   - Risk-Free Rate Shift
   - Credit Spread Shift
   - Crypto Liquidity Shock
   - FX Pair Move
   - Commodity Price Move
4. 支持点击 `Run Custom Scenario` 实时试算。
5. 支持保存自定义场景、加载历史场景、删除旧场景。
6. 自定义场景结果与系统内置 3 个固定场景并排展示。
7. 自定义场景会自动进入页面下方的 `Killer Output` 和 `Tail Risk` 综合分析，不再只是孤立结果。

核心文件包括：

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `backend/presentation/routes.py`
- `backend/presentation/models.py`
- `backend/database/scripts/user_preference.py`
- `frontend/src/pages/PortfolioPage.jsx`
- `frontend/src/services/portfolioService.js`

### 2. 为什么要做这些，这些修改有什么好处

原来的 `Stress & Tail Risk` 模块只有 3 个固定场景：

- Market Shake
- Rate Surprise
- Crypto Liquidity Shock

这三个场景虽然可以展示系统的基础风险测算能力，但它的问题也很明显：

1. 用户无法根据自己的投资假设构造小众场景。
2. 用户无法表达真实世界中更加复杂的黑天鹅冲击。
3. 所有用户看到的场景都一样，模块缺少个性化和可探索性。

这与真正的投资风控需求有差距。因为实际使用中，用户经常会问：

- 如果全球流动性突然收紧怎么办？
- 如果地缘冲突导致油价大涨、权益下跌怎么办？
- 如果美债利率再上行 100bp，我的组合会怎样？
- 如果 crypto 流动性和美元风险偏好同时恶化，会不会发生组合共振？

因此，自定义场景的好处非常明确：

- 从“系统给你看三个例子”升级成“用户可以自己提问，系统负责回答”。
- 提高模块的专业性和可用性。
- 能更真实地服务个性化风控与报告解释。
- 让 `Stress & Tail Risk` 从展示功能变成分析工具。

### 3. 怎么做的

这一部分我分成四层来完成：

1. 后端量化引擎扩展
2. 后端场景保存与 API
3. 前端场景编辑与展示
4. 数学公式与量化结果的逐步计算逻辑

---

### 3.1 后端量化引擎扩展

后端核心逻辑放在：

- `backend/application/services/portfolio/analytics.py`

我在这里增加了两类能力：

1. `get_custom_scenario_factor_definitions()`  
   暴露前端可编辑的全部风险因子定义、标签、分组、helper、默认值。

2. `compute_custom_scenario_impact()`  
   针对用户输入的场景参数，对当前组合逐资产、逐因子做冲击计算，并输出统一结构结果。

同时，我保留了原有系统场景的：

- `compute_scenario_impacts()`
- `scenario_shock_for_holding()`

这样系统场景与自定义场景共用同一输出结构，但实现路径分离，确保增量开发不会破坏旧逻辑。

---

### 3.2 后端场景保存与 API

场景保存与读取逻辑放在：

- `backend/application/services/portfolio/service.py`
- `backend/database/scripts/user_preference.py`
- `backend/presentation/routes.py`
- `backend/presentation/models.py`

我增加了以下能力：

1. 获取用户已保存的自定义场景
2. 预览一个未保存场景的实时测算结果
3. 保存一个场景
4. 删除一个场景

对应接口包括：

- `GET /users/{username}/portfolio/stress/custom-scenarios`
- `POST /users/{username}/portfolio/stress/custom-scenarios/preview`
- `PUT /users/{username}/portfolio/stress/custom-scenarios`
- `DELETE /users/{username}/portfolio/stress/custom-scenarios`

存储上，我使用用户偏好表扩展了：

```text
portfolio_custom_stress_scenarios
```

这意味着每个用户都有自己的压力测试场景库，互不影响。

---

### 3.3 前端 Scenario Studio 与场景展示

前端核心在：

- `frontend/src/pages/PortfolioPage.jsx`

我新增了一个完整的 `Scenario Studio`，包括：

1. `Scenario Name` 输入框
2. `Scenario Narrative` 说明输入框
3. 分组显示的风险因子编辑面板
4. `Run Custom Scenario`
5. `Save Scenario / Save Changes`
6. `Reset Draft`
7. 右侧 `Saved Scenario Library`
8. 右侧实时 `Preview` 结果卡片

我还把显示逻辑统一成：

```text
displayedStressScenarios = systemScenarios + savedCustomScenarios + livePreviewScenario
```

所以现在页面上看到的 stress cards，不再只是一组固定卡，而是一个统一的场景结果集合。

并且在下方综合分析中，自定义场景也会进入：

- `worst_scenario`
- `best_protection_scenario`
- `most_sensitive_factor`

即用户自定义结果会被正式纳入整页结论，而不是“只在右上角显示一下”。

---

### 3.4 数学公式：每个量化结果是如何计算出来的

这一小节是本模块最重要的说明部分。

下面给出当前代码版本中，`Stress & Tail Risk` 各类结果的真实计算方法。

#### 3.4.1 统一符号定义

假设组合中共有 `N` 个资产，第 `i` 个资产的组合权重为：

```text
w_i
```

其中：

```text
0 <= w_i <= 1
Σ w_i = 1
```

对于用户自定义输入的七个风险因子，先将百分比除以 100，转成小数形式：

```text
E = equity_market_return_pct / 100
V = implied_volatility_shift_pct / 100
R = risk_free_rate_shift_pct / 100
C = credit_spread_shift_pct / 100
L = crypto_liquidity_shock_pct / 100
F = fx_shock_pct / 100
M = commodity_price_return_pct / 100
```

对每个资产 `i`，系统会先计算它在当前场景下的总冲击：

```text
s_i
```

然后计算该资产对整个组合的加权影响：

```text
c_i = w_i × s_i
```

最终场景下组合整体冲击为：

```text
S = Σ c_i
```

页面展示的 `estimated_impact_pct` 为：

```text
estimated_impact_pct = 100 × S
```

#### 3.4.2 固定系统场景的冲击公式

固定场景目前仍保留原有结构，由 `scenario_shock_for_holding()` 决定每个资产的冲击值。

##### 场景一：Market Shake

对于第 `i` 个资产：

- 如果是成长股：

```text
s_i = -10.0%
```

- 如果是普通股票：

```text
s_i = -7.5%
```

- 如果是加密资产：

```text
s_i = -14.0%
```

- 如果是黄金：

```text
s_i = +3.5%
```

- 如果是其他期货：

```text
s_i = -3.0%
```

- 如果是外汇：

由 `_forex_shock(symbol, mode="risk_off")` 给出：

```text
若 quote = USD 且 base 属于风险敏感货币(AUD/NZD/CAD/NOK/SEK/GBP/EUR)，则 s_i = -2.2%
若 base = USD 且 quote 属于避险货币(JPY/CHF)，则 s_i = -1.8%
若 base = USD 且 quote 属于风险敏感货币，则 s_i = +1.5%
若 quote = USD 但不满足上面条件，则 s_i = -0.8%
否则 s_i = 0
```

##### 场景二：Rate Surprise

- 成长股：

```text
s_i = -7.0%
```

- 普通股票：

```text
s_i = -4.5%
```

- 加密资产：

```text
s_i = -7.5%
```

- 黄金：

```text
s_i = -2.0%
```

- 其他期货：

```text
s_i = -1.0%
```

- 外汇：

由 `_forex_shock(symbol, mode="usd_hawkish")` 决定：

```text
若 quote = USD 且 base 属于 AUD/NZD，则 s_i = -1.8%
若 quote = USD 且 base 不属于 AUD/NZD，则 s_i = -1.2%
若 base = USD 且 quote 不是避险货币，则 s_i = +1.2%
若 base = USD 且 quote 是避险货币(JPY/CHF)，则 s_i = +0.4%
否则 s_i = 0
```

##### 场景三：Crypto Liquidity Shock

- 若股票属于 crypto-linked stock：

```text
s_i = -6.0%
```

- 其他股票：

```text
s_i = -1.5%
```

- 加密资产：

```text
s_i = -18.0%
```

- 黄金：

```text
s_i = +1.8%
```

- 其他期货：

```text
s_i = -0.5%
```

- 外汇：

由 `_forex_shock(symbol, mode="crypto_stress")` 决定：

```text
若 quote = USD 且 base 属于 AUD/NZD/CAD，则 s_i = -0.8%
若 base = USD 且 quote 属于避险货币(JPY/CHF)，则 s_i = -0.4%
否则 s_i = 0
```

##### 固定场景的组合总冲击

固定场景的组合影响公式统一为：

```text
c_i = w_i × s_i
S = Σ c_i
estimated_impact_pct = 100 × S
```

##### Top Damage 与 Top Protection

固定场景中：

- `Top damage` 为 `weighted_impact_pct` 最小的资产：

```text
TopDamage = argmin_i (100 × c_i)
```

- `Top protection` 为 `weighted_impact_pct` 最大的资产：

```text
TopProtection = argmax_i (100 × c_i)
```

##### 固定场景的 Factor Attribution

固定场景目前不是多因子拆分，而是采用单一“主敏感因子”表达：

```text
factor_attribution = [
  {
    factor_key: scenario_key,
    label: sensitive_factor,
    portfolio_impact_pct: estimated_impact_pct
  }
]
```

也就是说，固定场景的 `Factor Attribution` 当前是一个“场景级主驱动标签”，不是逐宏观因子的精细拆解。

---

#### 3.4.3 固定场景的 confidence 是如何得到的

这里需要特别说明：

当前 `Stress & Tail Risk` 模块里的 `confidence`，不是统计意义上的概率置信度，也不是通过历史回测估计出来的置信区间。

它本质上是一个规则型、解释型标签。

当前代码中：

```text
Market Shake -> "High"
Rate Surprise -> "Medium"
Crypto Liquidity Shock -> 若组合中存在 crypto 资产则为 "High"，否则为 "Medium"
```

可以写成条件表达式：

```text
confidence(MarketShake) = High
confidence(RateSurprise) = Medium
confidence(CryptoLiquidityShock) =
    High,  if exists holding with category = crypto
    Medium, otherwise
```

因此，这里的 `confidence` 不是由数学回归模型算出来的，而是由场景设计者根据场景对当前组合的相关性和解释性给出的规则标记。

换句话说：

- 它表达的是“这个场景对当前组合有多相关、解释性有多强”
- 不是“这个场景发生概率有多大”
- 也不是“这个冲击估计误差有多小”

这点在文档中必须明确说明，避免把它误读成统计置信度。

---

#### 3.4.4 自定义场景的资产级多因子冲击公式

自定义场景与固定场景最大的不同，是它采用逐资产、逐因子的组件式冲击计算。

对任意资产 `i`，先计算一个因子分量向量：

```text
a_i = [a_i,1, a_i,2, ..., a_i,K]
```

其中 `K` 是当前启用的风险因子数量。

然后该资产的总冲击为：

```text
s_i = Σ_k a_i,k
```

但代码中还加了一个上限裁剪机制 `_scale_components_to_cap(cap=0.95)`，也就是：

若：

```text
t_i = Σ_k a_i,k
```

则先做裁剪：

```text
t_i_clipped = clip(t_i, -0.95, +0.95)
```

如果 `t_i` 超出范围，就按照比例整体缩放所有分量：

```text
scale_i = t_i_clipped / t_i
a_i,k' = scale_i × a_i,k
```

最后总冲击变成：

```text
s_i = Σ_k a_i,k' = t_i_clipped
```

这个设计的作用是防止极端输入下单个资产被冲成不现实的超过 `-95%` 或 `+95%` 的收益率。

---

#### 3.4.5 自定义场景下不同资产类别的具体公式

##### A. 股票资产

设该股票不是现金资产。

如果是防御型久期资产 `SHY / IEF / TLT`：

```text
a_equity   = 0.14 × E
a_vol      = -0.06 × V
a_rates    = -0.72 × R
a_credit   = -0.12 × C
s_i        = a_equity + a_vol + a_rates + a_credit
```

如果是普通股票：

```text
a_equity = 0.92 × E
a_vol    = -0.18 × V
a_rates  = -0.20 × R
a_credit = -0.18 × C
a_liq    = 0
s_i      = a_equity + a_vol + a_rates + a_credit
```

如果是成长股：

```text
a_equity = 1.12 × E
a_vol    = -0.30 × V
a_rates  = -0.34 × R
a_credit = -0.30 × C
a_liq    = 0
s_i      = a_equity + a_vol + a_rates + a_credit
```

如果是 crypto-linked stock，则额外叠加：

```text
a_liq = 0.34 × L
```

因此 crypto-linked growth stock 的总冲击为：

```text
s_i = 1.12E - 0.30V - 0.34R - 0.30C + 0.34L
```

##### B. 加密资产

```text
a_equity = 0.45 × E
a_vol    = -0.20 × V
a_rates  = -0.10 × R
a_credit = -0.06 × C
a_liq    = 1.00 × L
s_i      = 0.45E - 0.20V - 0.10R - 0.06C + 1.00L
```

##### C. 期货资产

如果是黄金：

```text
a_commodity = 1.00 × M
a_equity    = -0.08 × E
a_vol       = 0.10 × V
a_rates     = -0.20 × R
a_credit    = 0.06 × C
s_i         = 1.00M - 0.08E + 0.10V - 0.20R + 0.06C
```

如果是其他商品期货：

```text
a_commodity = 0.85 × M
a_equity    = 0.18 × E
a_vol       = -0.08 × V
a_rates     = -0.05 × R
a_credit    = -0.08 × C
s_i         = 0.85M + 0.18E - 0.08V - 0.05R - 0.08C
```

##### D. 外汇资产

外汇资产会先判断符号是否能整理成合法的 6 位货币对。

若不是合法 6 位货币对，则：

```text
s_i = F
```

若是合法货币对，设：

```text
pair = BASE / QUOTE
```

先有直接汇率冲击：

```text
a_fx = F
```

若 `QUOTE = USD`：

```text
a_rates = -0.28 × R
```

如果 `BASE` 属于风险敏感货币集合：

```text
a_equity = 0.12 × E
a_credit = -0.08 × C
```

如果 `BASE` 属于避险货币集合 `JPY / CHF`：

```text
a_equity = -0.06 × E
a_credit = 0.05 × C
```

若 `BASE = USD`：

```text
a_rates = 0.28 × R
```

如果 `QUOTE` 属于风险敏感货币：

```text
a_equity = -0.10 × E
a_credit = 0.07 × C
```

如果 `QUOTE` 属于避险货币：

```text
a_equity = 0.06 × E
a_credit = -0.05 × C
```

最终：

```text
s_i = a_fx + a_equity + a_rates + a_credit
```

然后再经过 `[-95%, +95%]` 的总冲击裁剪。

---

#### 3.4.6 自定义场景的单资产影响如何转成组合影响

对每个资产 `i`，求得资产级总冲击 `s_i` 后，计算组合中的加权影响：

```text
c_i = w_i × s_i
```

前端展示时：

```text
shock_pct = 100 × s_i
weighted_impact_pct = 100 × c_i
```

因此：

- `shock_pct` 表示“这个资产本身在该场景下跌/涨多少”
- `weighted_impact_pct` 表示“这个资产对整个组合净值造成多少百分点的拖累/保护”

---

#### 3.4.7 自定义场景的 Factor Attribution 是如何算出来的

这是自定义场景最关键的量化解释部分。

对每个资产 `i`、每个风险因子 `k`，都有一个因子分量：

```text
a_i,k'
```

这个值是裁剪后的最终分量值。

组合层面的某个因子总贡献为：

```text
FA_k = Σ_i (w_i × a_i,k')
```

前端展示的 `portfolio_impact_pct` 为：

```text
portfolio_impact_pct(k) = 100 × FA_k
```

因此，一个场景的 `factor_attribution` 列表就是：

```text
factor_attribution = [
  {factor_key: k1, portfolio_impact_pct: 100 × FA_k1},
  {factor_key: k2, portfolio_impact_pct: 100 × FA_k2},
  ...
]
```

然后按绝对值大小排序：

```text
sort by |portfolio_impact_pct(k)| descending
```

排序后第一名的因子，会被当作：

```text
top_factor = argmax_k |portfolio_impact_pct(k)|
```

这也就是自定义场景中显示的 `sensitive_factor`。

也就是说，`Factor Attribution` 不是主观写出来的，而是：

1. 先算每个资产的每个因子分量
2. 再乘资产权重
3. 再在组合层面按因子聚合
4. 最后按绝对影响排序

这是一个标准的“自下而上、先资产后组合”的归因过程。

---

#### 3.4.8 自定义场景下单个资产的 factor breakdown 是如何算出来的

除了组合层面的 `factor_attribution`，系统还为每个资产保存了自己的 `factor_breakdown`：

```text
factor_breakdown_i(k) = 100 × a_i,k'
```

它表示：

- 在这个场景下，对资产 `i` 来说，因子 `k` 单独贡献了多少百分点冲击

举例来说，如果某个成长股在自定义场景下：

```text
a_equity = -0.056
a_vol    = -0.018
a_rates  = -0.010
a_credit = -0.006
```

那么该资产的：

```text
factor_breakdown = {
  equity_market_return_pct: -5.6,
  implied_volatility_shift_pct: -1.8,
  risk_free_rate_shift_pct: -1.0,
  credit_spread_shift_pct: -0.6
}
```

而该资产的总冲击就是：

```text
shock_pct = -5.6 - 1.8 - 1.0 - 0.6 = -9.0%
```

如果它在组合中的权重是 `12%`，则它对组合的拖累为：

```text
weighted_impact_pct = 12% × (-9.0%) = -1.08%
```

---

#### 3.4.9 自定义场景的 Top Damage 与 Top Protection

系统会对 `asset_impacts` 按 `weighted_impact_pct` 升序排序：

```text
asset_impacts.sort by weighted_impact_pct ascending
```

所以：

- 第一名就是 `Top Damage`
- `weighted_impact_pct` 最大的资产就是 `Top Protection`

数学上：

```text
TopDamage = argmin_i (100 × w_i × s_i)
TopProtection = argmax_i (100 × w_i × s_i)
```

这两个值分别代表：

- 哪个资产最拖累组合
- 哪个资产最能提供对冲或缓冲

---

#### 3.4.10 自定义场景的 confidence 是如何得到的

和固定场景一样，这里必须说明真实逻辑。

当前代码中，自定义场景的 `confidence` 不是由统计模型计算出来的，而是直接标记为：

```text
confidence = "User-defined"
```

也就是说：

- 它不是概率意义上的置信度
- 不是通过历史命中率回归算出来的
- 也不是通过参数不确定性传播得到的置信区间

这个字段当前表达的是：

- 这是一个由用户主动定义的 deterministic stress map
- 系统负责做冲击传播和组合聚合
- 但不对该场景“发生概率”或“预测可信度”作统计估计

这是一种诚实且可解释的设计。

如果未来需要把 `confidence` 做成真正的量化值，可以考虑以下方向：

```text
confidence_score
= α × 历史相似场景命中率
+ β × 因子输入是否处于历史可观测区间
+ γ × 当前组合与该场景的暴露匹配度
+ δ × 数据覆盖质量分数
```

但当前版本中，这一步还没有被实现，因此文档里不能把当前 `confidence` 误写成“模型算出来的概率分数”。

---

#### 3.4.11 Killer Output 是如何由多个场景汇总出来的

在系统场景与自定义场景合并后，页面下方的 `killer_output` 会从整个场景集合中生成：

设场景集合为：

```text
Ω = {scenario_1, scenario_2, ..., scenario_m}
```

其中每个场景都有一个：

```text
estimated_impact_pct_j
```

则：

##### 最差场景

```text
worst_scenario = argmin_j estimated_impact_pct_j
```

##### 最佳保护场景

```text
best_protection_scenario = argmax_j estimated_impact_pct_j
```

这里要注意，`best_protection_scenario` 并不表示“赚钱最多的资产”，而是：

- 哪个场景下，组合整体表现相对最好
- 并在该场景中记录相应的 `top_protection_driver`

##### 最敏感因子

所有场景的 `factor_attribution` 会一起扫描，找出绝对影响最大的因子：

```text
MostSensitiveFactor
= argmax over all scenarios and all factors of |portfolio_impact_pct|
```

所以它是一个跨场景汇总的“全组合最敏感因子”。

---

### 4. 后续还有哪些改进

这个模块后续还有非常大的增强空间，尤其是从“规则型 deterministic stress tool”继续升级为“可校准、可比较、可回测”的专业风险分析工具。

我建议后续优先做以下方向：

1. 把 `confidence` 从规则标签升级为真正的量化置信度。
2. 为固定场景也增加多因子归因，而不是只给一个主敏感标签。
3. 增加场景复制、导入、导出和分享能力。
4. 增加多场景并行对比模式，而不只是逐个查看卡片。
5. 加入历史相似事件回放，帮助用户理解当前自定义场景与历史真实事件的接近程度。
6. 用协方差矩阵或因子相关性做二阶传播，而不是只做一阶 deterministic mapping。
7. 增加 Monte Carlo 扰动，让用户看到场景结果的区间，而不只是单点结果。
8. 增加场景版本管理，便于用户持续迭代自己的压力测试模板。

---

## 总结

Week 7 到 Week 8 这五部分工作，表面上看分别属于注册认证、组合编辑、导航视觉、图表展示和压力测试，但它们实际上共同提升了同一件事：让项目从“能运行”更进一步走向“能被真实用户顺畅使用、愿意使用，而且能做更深入分析”。

这五部分的整体价值可以概括为：

1. 第一部分解决了用户入口问题，让注册与登录链路真正可用。
2. 第二部分把 `Portfolio` 的组合编辑能力从受限表单升级成更真实的资产配置工具。
3. 第三部分让系统导航状态清晰可辨，提升全站使用体验。
4. 第四部分让 `Performance & Drivers` 的图表更有信息密度和分析价值。
5. 第五部分则把 `Stress & Tail Risk` 从固定场景展示页，升级成用户可自主定义问题并获得量化答案的风险分析模块。

如果把这五项工作放在一起看，它们共同完成的是：

- 提升可用性
- 提升可解释性
- 提升交互质量
- 提升分析深度
- 提升系统从 demo 向产品演进的完整度

这也是我在本阶段工作的核心目标。
