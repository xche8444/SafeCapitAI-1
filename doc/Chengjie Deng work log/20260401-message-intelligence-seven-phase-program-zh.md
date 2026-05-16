# Message Intelligence 七阶段升级工作记录

## 项目目标

这份工作记录总结了在现有 `Message Intelligence` 基础上完成的七个阶段升级。目标不是零散地加几个功能，而是把这个模块逐步升级成一个在以下几个方面都更完整的系统：

- 预测语义更清晰
- 资产识别更完整
- 新闻源质量更高
- 市场数据架构更稳定
- 前端入口更可直接使用

整个七阶段的推进顺序是有意设计过的：先修正语义和标签，再扩数据和来源，再统一底层 provider，最后把能力真正放到前端给用户使用。

## 最终总体结果

七个阶段完成后，项目获得了以下能力提升：

- 明确区分情绪模型置信度与价格预测可靠性
- 提供真正的预测区间，而不是单个混合 confidence 分数
- 股票反应标签具备交易时段感知能力
- 股票、crypto、forex、futures、market 等资产的 alias 和实体识别覆盖更广
- 新闻源更丰富、质量更高
- 增加了 source-level dedupe
- 基于 FMP 和 provider symbol mapping 建立了新的多资产行情基础设施
- 后端市场数据入口统一到了 adapter 层
- 支持列表外资产的 open-world / blind search
- 标准 publisher 不足时可触发定向 blind-search 新闻发现
- 前端页面已经可以直接使用自由资产搜索能力

## 为什么要按阶段推进

推进顺序非常重要。

如果一开始就加更多数据源和 crawler，而不先把“分数到底是什么意思”“标签是不是合理”“预测有没有解释性”这些问题解决掉，只会把噪声放大。

因此，前几个阶段优先做的是正确性和可解释性；中间阶段做来源质量和底层架构；最后阶段再把能力做成真正可用的前端入口。

## 第一阶段：置信度语义、预测区间与股票交易时段感知反应

### 为什么这一阶段必须先做

原始版本存在三个关键产品问题：

- 界面把 sentiment confidence 和 prediction confidence 混在了一起
- 后端说自己有 confidence interval，但实际上并没有真正返回区间
- 股票反应标签使用了过于粗糙的 rolling `24h` 逻辑，没有考虑交易时段

如果这些问题不先修，后续不管扩多少新闻源，最终结果都会让用户更难理解。

### 做了什么

- 拆开 `sentiment_confidence` 和 calibration-based `prediction_reliability`
- 增加 predicted next-day move 的区间输出
- 将股票 realized reaction 改为交易时段感知口径
- 更新 feed 和 summary UI，使其能展示：
  - 情绪模型 confidence
  - prediction reliability
  - predicted range
  - stock 与连续市场不同的 horizon 文案

### 怎么做的

这一阶段的修改跨越前后端完整链路：

- `backend/application/services/messages/calibration.py`
- `backend/application/services/messages/price_response.py`
- `backend/application/services/messages/service.py`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

calibration 层被扩展为返回 interval 上下界和 interval confidence level。price-response 层针对股票加入 session-aware 标注逻辑。前端展示合同和文案同步对齐新的后端语义。

### 最终成果

系统现在可以明确解释：

- 情绪模型有多确定
- 价格预测映射有多可靠
- 预测区间的合理范围是什么
- 股票和其他市场的“next-day reaction”分别是什么意思

这一阶段把模块从“有意思的 demo”推进成了更像分析产品的能力。

## 第二阶段：实体识别与 alias 覆盖扩展

### 为什么这一阶段要做

最初的资产识别层覆盖面太窄，只能较好地处理少量热门资产。对于一个真正面向多资产的消息系统来说，这远远不够。

如果 alias 覆盖不够，系统就会：

- 漏掉相关报道
- 错过文章中的上下文匹配
- 在 watchlist 稍微扩展后迅速退化

### 做了什么

- 把资产规范化从少量硬编码扩展到更通用的 alias 生成机制
- 增加公司名短名、标点变体、symbol 变体、pair 变体等
- 扩大热门资产覆盖范围，覆盖到：
  - stocks
  - crypto
  - forex
  - futures
- 增强了单词级公司名的歧义处理
- 扩展 source discovery 的早期过滤依据，让它不只看 aliases，也看：
  - query terms
  - context terms

### 怎么做的

主要改动集中在：

- `backend/application/services/messages/assets.py`
- `backend/application/services/messages/sources.py`

资产层被重构成更丰富的 canonical asset 表达，然后 news discovery 也同步升级去利用这些更强的 alias / query / context 信息。

### 最终成果

系统在识别列表外、冷门或扩展 watchlist 资产时明显更稳，为后面 blind search 和 source 扩展打下了基础。

## 第三阶段：扩展 stock/macro 新闻源并加入 source-level dedupe

### 为什么这一阶段要做

当资产识别能力提升后，下一个瓶颈就变成了新闻覆盖质量。原来的 stock/macro 新闻源仍然偏薄，而且多个源可能会把同一条事件重复推送，导致一个事件看起来像多条独立 alpha。

### 做了什么

- 新增更高质量的 stock/macro 来源：
  - Yahoo Finance
  - CNBC Finance
  - Nasdaq Markets
  - Federal Reserve Press Releases
- 实现 source-level dedupe
- dedupe 的规则基于：
  - canonical URL
  - 同一天的标准化标题
  - provider 优先级
- 同标题但不同天的 follow-up 会被保留
- coverage metadata 里增加 deduped 状态

### 怎么做的

核心改动在：

- `backend/application/services/messages/sources.py`
- `backend/test_message_intelligence.py`

先收集候选文章，再基于 provider 质量和优先级进行跨源去重，最后才进入持久化和打分流程。

### 最终成果

这一阶段同时提升了两件事：

- stock/macro 资产的覆盖范围
- 文章集合的质量与干净程度

也就是说，系统既看得更广，又更不容易把同一件事重复算多次。

## 第四阶段：crypto / forex 新闻源筛选与 RSS-first 纪律

### 为什么这一阶段要做

在 stock/macro 侧稳定后，下一步就是扩展 crypto 和 forex 的来源。但这一步如果处理不好，很容易为了“多来源”而牺牲源质量与维护成本。

这一阶段最核心的设计原则，就是坚持 RSS-first，而不是立刻走 crawler-heavy 路线。

### 做了什么

- 针对候选 crypto / macro / FX 来源，评估了：
  - RSS 是否稳定
  - 正文是否好抽取
  - 重复率是否过高
- 最终选定最适合项目的新增来源：
  - CoinDesk
  - Federal Reserve Monetary Policy
- 保留并验证已有的互补来源：
  - CryptoSlate
  - The Block
  - FXStreet
- 为新增来源补全 source credibility
- 维持 RSS-first 管线，而不是盲目上 crawler

### 怎么做的

主要改动在：

- `backend/application/services/messages/sources.py`
- `backend/application/services/messages/scoring.py`

这一阶段的重点不是增加最多的源，而是选择最适合当前项目、最稳定、最容易维护的一组源。

### 最终成果

crypto 和宏观/外汇侧的覆盖更强了，同时没有引入 crawler 膨胀问题，保持了系统的可维护性和稳定性。

## 第五阶段：FMP client 与 provider symbol mapping

### 为什么这一阶段要做

当消息管线越来越完整后，更大的平台层问题开始显现：现有市场数据体系依赖多个 provider 的直接假设和旧 symbol 约定，这会让多资产支持越来越难维护。

### 做了什么

- 新增 `FmpClient`
- 支持：
  - single quote
  - batch quote
  - historical EOD
  - search-name
  - commodities list
- 设计并实现 `reference.asset_provider_symbols`
- 为现有资产建立 provider 映射
- 增加 schema / migration / seed，使项目当前资产可以统一映到 FMP

### 怎么做的

主要文件包括：

- `backend/application/clients/fmp_client.py`
- `backend/database/scripts/asset_provider_symbols.py`
- `backend/database/schema/create_tables.sql`
- `backend/database/schema/create_index.sql`
- `backend/database/schema/insert_data.sql`
- `backend/database/schema/extend_cryptocurrencies_for_assets.sql`
- `backend/database/schema/alter_20260331_asset_provider_symbols.sql`

### 最终成果

项目现在拥有了一个可覆盖多资产类别的新 provider 基础设施，支持：

- stock
- crypto
- forex
- futures
- market/index

这一阶段还没有强行把所有现有接口都切到 FMP，但已经把最关键的基础层搭好了。

## 第六阶段：统一市场数据 provider adapter

### 为什么这一阶段要做

有了 FMP 和 symbol mapping 之后，新的问题是后端内部仍然存在大量直接 new market client、各处独立处理 provider 的逻辑。这会让 provider 切换、fallback 规则和排查数据问题都非常痛苦。

### 做了什么

第六阶段实际上分成了几个连续的小步完成。

第一步，建立统一的 market-data adapter：

- 新增：
  - `backend/application/services/market_data_provider.py`
- 把 `backend/application/main.py` 里的主行情入口统一切到 adapter

第二步，把 legacy current-price 路由和 message intelligence 的 `price_response` 也统一接到同一个 adapter：

- `backend/presentation/routes.py`
- `backend/application/services/messages/price_response.py`

第三步，把剩余直接 market client 调用再收一层：

- `backend/application/services/stock_snapshots.py`
- `backend/application/clients/chat_logic.py`

### 怎么做的

adapter 统一了这些能力：

- provider 选择
- lazy initialization
- fallback 顺序
- 按资产类别分流
- DB-first 或 provider-fallback 的路径管理

同时补了多组测试，覆盖：

- market-data adapter 自身
- stock snapshots
- chat logic 的 market enrichment
- message price-response 与 adapter 的衔接

### 最终成果

到第六阶段结束时，后端市场数据入口已经大幅收敛到统一的 adapter 层。provider 逻辑不再分散在各个 route 和 service 里。

这为后续继续做：

- provider health tracking
- fallback observability
- unmapped asset audit
- 更低风险的 provider 切换

提供了更好的基础。

## 第七阶段：open-world 资产搜索与前端 direct search 工作流

### 为什么这一阶段要做

到这一步，后端能力已经更完整，但用户仍然缺少一个直接可用的入口：

- 系统需要支持内置列表之外的资产
- 用户需要能在前端直接触发这件事，而不是只能通过后端逻辑间接获得

这一阶段是从审阅 `standalone_fetch_asset_news_fixed.py` 这个原型脚本开始的。这个脚本里有一些有价值的思路，但不适合整份直接合入正式代码，因为仓库当前的正式链路已经比它更成熟。

### 后端做了什么

- 先审阅独立脚本，提取真正值得保留的思路
- 明确决定 **不** 直接把独立脚本整份塞进项目
- 新增 `backend/application/services/messages/asset_resolver.py`
- 在 `backend/application/services/messages/assets.py` 增加 `is_curated_asset_query()`
- 把 FMP `search-name` 接入 message asset-resolution
- 更新 message service 的用户入口，使它先做 open-world asset resolution，再进入正常新闻链路
- 当标准 curated publisher 覆盖不足时，新增 targeted discovery fallback：
  - Google News Search
  - Finviz Quote News

这让系统对列表外资产的 blind search 不再只是“弱兜底”，而是变成了更像真实 open-world 查询的能力。

### 前端做了什么

- 新增 direct-search 组件：
  - `frontend/src/components/messages/MessageAssetQuickSearch.jsx`
- 扩展：
  - `frontend/src/services/messageIntelligenceService.js`
- 把 direct-search 工作流接入：
  - `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

这个前端入口提供了：

- 通过 `/api/assets/search` 获取模糊提示
- 即使提示为空，也可以直接执行 blind search
- 支持按类别切换：
  - stock
  - crypto
  - forex
  - futures
- direct search 会临时覆盖 watchlist 选择
- 右侧 `Summary` 会尽量跟随后端解析后的 canonical asset，而不是死拿原始输入

### 怎么做的

这一阶段最重要的产品决策是：不要求用户先把资产加进 watchlist 才能用 Message Intelligence。

具体方式是：

- watchlist 选择器继续保留
- direct search 作为并列入口存在
- direct search 可以直接提交原始输入
- 如果搜索结果恰好已经在 watchlist 中，就自然回到 watchlist 资产

这样就实现了“既不破坏原有 watchlist 体验，又能把 blind search 真正开放给用户”。

### 最终成果

用户现在可以直接对以下输入运行 Message Intelligence：

- ticker
- 公司名
- forex pair
- commodity 风格的查询

即使这个资产并不在当前 watchlist 里，也能用。

这一阶段是真正把前面后端 blind-search 能力变成产品能力的关键一步。

## 整体验证

整个七阶段过程中，验证是持续进行的。

代表性的后端验证包括：

- `backend/test_message_intelligence.py`
- `backend/test_message_impact_scoring.py`
- `backend/test_fmp_client.py`
- `backend/test_market_data_provider.py`
- `backend/test_stock_snapshots.py`
- `backend/test_chat_logic_market_data.py`
- `backend/test_message_blind_search.py`
- `python -m compileall ...`
- `git diff --check`

前端完整构建在当前环境下受限于没有 `node` 和 `npm`，因此无法在这个 sandbox 里完成完整 build。但我仍然做了静态一致性检查和代码路径审阅，后端相关验证在各阶段推进过程中均已通过。

## 七个阶段完成后的项目状态

七个阶段完成后，`Message Intelligence` 在四个维度上都有了明显升级。

### 1. 可解释性

模块现在更清楚地表达它到底在说什么。sentiment confidence、prediction reliability、interval range、observed reaction horizon 不再混成一个模糊的 confidence 概念。

### 2. 数据质量

项目现在拥有：

- 更广的 source coverage
- 更强的 alias coverage
- source-level dedupe
- 更严格的 source selection 纪律
- 更合理的股票反应标签

### 3. 平台架构

项目现在拥有：

- FMP 集成
- provider symbol mapping
- 统一的 market-data adapter
- 更少的 provider 逻辑重复

### 4. 产品可用性

项目前端现在已经支持 direct asset search，意味着 blind-search 能力不再只是后端里的隐藏能力，而是用户能实际点击使用的功能。

## 为什么这七阶段升级有价值

最重要的价值不在于某一个 patch，而在于整个升级顺序是正确的：

- 先让预测语义可信
- 再提升实体识别
- 再提升来源质量
- 再重构 provider 架构
- 最后把能力开放给用户

正因为顺序合理，最终结果不是单纯“功能更多了”，而是 `Message Intelligence` 作为一个整体，变得更一致、更可解释，也更容易继续扩展。

## 建议的下一步

在这七个阶段之后，最值得继续做的方向是可观测性和运维工具层，尤其是：

- provider health tracking
- fallback visibility
- unmapped asset audit
- direct-search usage telemetry

这些能力会让现在的新架构更容易长期维护和继续优化。
