# News 获取途径总结

本文总结当前仓库里 `news` 数据的主要获取路径、涉及文件、外部渠道、落库/落盘位置，以及前端消费方式。

## 1. 当前主路径：Message Intelligence News

这是当前新的统一 News 架构，也是 `/api/messages/news/*` 这一组接口背后的主实现。

### 1.1 入口文件

- `backend/application/main.py`
  - 暴露统一接口：
    - `GET /api/messages/news/summary`
    - `GET /api/messages/news/feed`
    - `GET /api/messages/news/coverage`
    - `POST /api/messages/news/refresh`
- `backend/application/services/messages/service.py`
  - 负责调度抓取、去重、相关性评分、情绪评分、聚合和落库。
- `backend/application/services/messages/assets.py`
  - 负责资产规范化、别名扩展、查询词扩展。
- `backend/application/services/messages/sources.py`
  - 负责 publisher whitelist、RSS/Atom 发现、主页 crawl fallback、正文提取。

### 1.2 获取渠道

当前主路径不依赖第三方聚合 API，采用 publisher-whitelist 模式。

#### 白名单 publisher

- Reuters Markets
- MarketWatch
- FXStreet
- Cointelegraph
- CryptoSlate
- Decrypt
- The Block
- Kitco News

#### 渠道类型

- 直接 RSS / Atom feed
- 从 publisher 首页自动发现 feed
- 限制性 homepage crawl fallback

#### 解析与提取工具

- `feedparser`
  - 用于 RSS / Atom 解析
- `trafilatura`
  - 当前实际正文提取 fallback
- `fundus`
  - 预留 best-effort 提取入口，目前代码里已接好接口，但运行时可能未安装或未启用
- `requests + BeautifulSoup`
  - 用于 feed discovery 和主页 crawl

### 1.3 数据处理逻辑

`backend/application/services/messages/service.py` 负责以下逻辑：

- 从 `assets.py` 获取 canonical asset
- 从 `sources.py` 拉取候选新闻
- 按 canonical URL 和 title hash 去重
- 计算 relevance score
- 计算 sentiment score
- 聚合 summary / feed / coverage
- 在新闻为空或 coverage 太低时返回：
  - `insufficient_data`
  - `low_coverage`
- 明确避免把“没有新闻”映射成 `0` 分

### 1.4 落库位置

当前主路径会复用现有数据库表：

- `raw_data.raw_news`
  - 原始新闻记录
- `clean_data.clean_news`
  - 清洗后的新闻记录
- `metadata.data_sources`
  - 数据源信息

同时复用 ingestion job 日志：

- `database.scripts.data_ingestion.log_ingestion_job`
- `database.scripts.data_ingestion.update_ingestion_job`

### 1.5 当前适用资产

在 `backend/application/services/messages/assets.py` 中，当前有重点规范化支持的资产包括：

- `AAPL`
- `TSLA`
- `BTC`
- `EURUSD`
- `GOLD`
- `MARKET`

其中还支持：

- alias expansion
- query term expansion
- 模糊 ticker / display name 归一化
- forex 如 `EUR/USD -> EURUSD`
- gold / bullion / xauusd 归一化

## 2. 数据层并行实现：data/connectors

仓库里还有一套与 Message Intelligence 思路一致的数据层 connector 实现：

- `data/connectors/news_sources.py`
- `data/connectors/message_assets.py`

这套文件与 `backend/application/services/messages/*.py` 基本同构，作用是给数据层 ETL / scheduler 复用相同的 publisher-whitelist 思路。

当前在应用主运行链路里，实际被 API 直接调用并已验证的是：

- `backend/application/services/messages/assets.py`
- `backend/application/services/messages/sources.py`
- `backend/application/services/messages/service.py`

而 `data/connectors/*` 更像是数据层的平行实现和扩展位。

## 3. 保留旧路径：Legacy News Ingestion Pipeline

仓库中仍保留旧的新闻采集和抽取链路，没有删除。

### 3.1 入口文件

- `data/news_ingestion.py`
  - 旧版抓取调度入口
- `data/news_extractor.py`
  - 旧版正文提取、coin tagging、入库和清洗入口

### 3.2 当前执行顺序

`data/news_ingestion.py` 现在的逻辑是：

1. 先尝试调用新的 `MessageIntelligenceService.refresh_news(...)`
2. 如果主路径异常，则继续保留 legacy 采集逻辑可用

也就是说，这个文件已经变成“新路径优先，旧路径兜底/保留”的状态。

### 3.3 Legacy 外部渠道

#### 第三方聚合 API

- NewsData
- NewsAPI
- GNews
- Mediastack

#### RSS feeds

- Cointelegraph
- CryptoSlate
- The Block
- Decrypt

### 3.4 Legacy 落盘目录

`data/news_ingestion.py` 和 `data/news_extractor.py` 会使用以下目录：

- `data/NEWS_DATA/IN_PROGRESS`
- `data/NEWS_DATA/PROCESSED`
- `data/NEWS_DATA/ARCHIEVE`
- `data/NEWS_DATA/NEWS_EXTRACTED`
- `data/NEWS_DATA/NEWS_EXTRACTED_ARCHIEVE`
- `data/NEWS_DATA/LOGS`
- `data/NEWS_DATA/seen_urls.txt`

这些目录主要用于 CSV 中间产物、抽取结果、归档和去重追踪。

### 3.5 Legacy 正文提取渠道

`data/news_extractor.py` 会对文章正文做多层提取：

- `trafilatura`
- `newspaper3k`
- `readability-lxml`
- `playwright`
  - 针对需要渲染的页面
- `requests + BeautifulSoup`
  - 最终兜底

### 3.6 Legacy 后处理

`data/news_extractor.py` 还会做：

- coin ticker / coin name tagging
- crypto id 映射
- 调用 `backend.database.scripts.data_ingestion.news_ingestion(...)`
- 调用 `data_cleaning_pipeline.run_news_pipeline(...)`

所以 legacy 链路是“抓取 -> CSV -> 正文抽取 -> tagging -> 入库/清洗”的批处理风格。

## 4. 前端当前如何消费 News

### 4.1 Message Intelligence 页面

- `frontend/src/services/messageIntelligenceService.js`
  - 直接调用 `/api/messages/news/*`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
  - 新统一页面的 News tab / All tab 会走这套接口

这是新页面的主消费路径。

### 4.2 Dashboard 新闻区

- `frontend/src/components/NewsSection.js`

当前顺序是：

1. 先调用 `messageIntelligenceService.getNewsFeed(...)`
2. 再调用 `messageIntelligenceService.getNewsSummary(...)`
3. 如果 Message Intelligence 没拿到数据，再 fallback 到旧接口：
   - `/api/news/sentiment`
   - `/api/news/current`

因此 Dashboard 目前是“新接口优先，旧接口兜底”的混合模式。

## 5. 旧接口仍然存在

为了兼容现有功能，旧入口没有被移除。

### 5.1 旧 API

在 `backend/application/main.py` 中，旧接口仍保留：

- `/api/news/sentiment`
- `/api/news/sentiment/summary`
- `/api/news/current`

这些接口目前仍被 Dashboard fallback 路径依赖。

## 6. 现在可以怎么理解整个 News 架构

可以把当前仓库里的 news 获取方式理解成两层：

### 6.1 在线主链路

- 文件：
  - `backend/application/services/messages/assets.py`
  - `backend/application/services/messages/sources.py`
  - `backend/application/services/messages/service.py`
  - `backend/application/main.py`
- 渠道：
  - publisher whitelist
  - RSS / Atom
  - feed discovery
  - limited crawl fallback
  - trafilatura / fundus
- 用途：
  - 支撑 `/api/messages/news/*`
  - 支撑 Message Intelligence 页面
  - 支撑 Dashboard 的新优先新闻获取

### 6.2 保留批处理链路

- 文件：
  - `data/news_ingestion.py`
  - `data/news_extractor.py`
  - `data/connectors/news_sources.py`
  - `data/connectors/message_assets.py`
- 渠道：
  - NewsData / NewsAPI / GNews / Mediastack
  - RSS feeds
  - trafilatura / newspaper3k / readability / playwright
- 用途：
  - 保留 ETL / scheduler / CSV 中间产物流程
  - 兼容旧数据处理方式
  - 在数据层继续承担补充与扩展角色

## 7. 当前建议

如果后续要继续扩展 News，优先看下面这些文件：

- `backend/application/services/messages/assets.py`
- `backend/application/services/messages/sources.py`
- `backend/application/services/messages/service.py`
- `frontend/src/services/messageIntelligenceService.js`
- `frontend/src/components/NewsSection.js`

如果是排查旧 CSV/批处理问题，再看：

- `data/news_ingestion.py`
- `data/news_extractor.py`
- `data/connectors/news_sources.py`

## 8. 一句话结论

当前仓库里获取 news 的主方式，已经是 Message Intelligence 这套基于 publisher whitelist 的在线抓取与聚合链路；旧的 API 聚合 + CSV + extractor 流程仍然保留，但更偏向兼容和数据层批处理用途。
