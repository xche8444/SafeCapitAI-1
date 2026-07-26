# SafeCapitAI 辅助开发基底项目说明

## 项目描述

本项目基于客户提供的 SafeCapitAI / Safeguard Investment Platform 底座进行二次开发，目标是为 SafeCapitAI 的反市场操纵与投资风险识别模块提供一个可运行、可扩展、可解释的开发基底。项目围绕多源金融信息分析展开，重点整合 News、Reddit/Social、Government/Macro 等数据来源，并在现有 Dashboard 基础上加入 Cross-Source Sentiment Analysis 页面，用于比较不同来源的情绪分数、数据覆盖度、来源可信度与风险权重。

当前开发重点不是简单展示新闻或社交媒体情绪，而是把多源数据转化为更适合客户理解和演示的风险解释结果。系统会根据数据覆盖率、资产相关性、时效性、置信度和来源类型计算 source risk，再用风险调整后的权重生成 overall sentiment score，帮助用户判断不同数据源对当前资产分析结果的贡献程度与不确定性。该项目可作为后续 Sprint 2、Sprint 3 以及 Final Demo 的功能集成基础，继续扩展到更完整的数据质量检查、风险模型验证、证据追踪和客户交付文档。

## 技术架构

项目采用 React + FastAPI + PostgreSQL + Redis + Docker 的全栈架构，并重点加入面向 AI/NLP 的金融文本分析能力。

前端部分基于 React / Vite 构建 Dashboard、NewsSection、SocialSection 和 CrossSourceSentimentPage，负责资产选择、数据展示、情绪对比、风险权重解释和用户交互流程。后端部分基于 FastAPI 提供数据访问接口，连接新闻、社交媒体、政府宏观信号、市场数据和消息分析模块。数据层使用 PostgreSQL 存储结构化金融数据、文章记录、情绪结果与缓存结果，并通过 Redis / 后台 worker 支持异步数据处理和刷新流程。项目使用 Docker Compose 统一本地部署环境，方便团队成员在不同电脑上以一致方式启动前端、后端、数据库和数据服务。

AI 方向的技术重点包括：

- 使用 FinBERT / 金融 NLP 模型进行新闻文本与金融消息情绪分析。
- 对 Reddit / Social 数据进行情绪分数提取、聚合和异常请求保护。
- 对 News、Social、Government 三类来源进行 cross-source sentiment comparison。
- 设计 source risk scoring 机制，将 coverage、relevance、freshness、confidence、source type 纳入统一风险模型。
- 使用 risk-adjusted weighted sentiment 方法生成 overall sentiment score，而不是简单平均不同数据源。
- 保留可解释性输出，包括每个来源的 risk label、weight、main risk driver 和 evidence basis。
- 为后续扩展预留接口，可继续加入历史可靠性、数据质量评分、来源可信度数据库、重复叙事检测和更完整的操纵风险识别模型。

整体架构既保留客户原有系统的可运行能力，也为 SafeCapitAI 的 AI 风险分析、金融文本理解、跨来源情绪比较和反操纵信号解释提供了可持续开发的基础。

## 项目职责

在本项目中，我承担并统筹了 P88 小组围绕 SafeCapitAI 反操纵模块的完整开发职责，覆盖项目管理、需求拆解、数据源分析、前后端集成、AI 风险模型设计、客户沟通、Demo 规划和交付文档整理。

具体职责包括：

- 作为项目管理和需求协调负责人，负责梳理客户会议内容、7.4 进度同步、7.11 客户补充要求，并将其转化为 Sprint 2 和 Sprint 3 的 Jira 任务规划。
- 负责把客户提出的“不能只做简单情绪分数展示”拆解为可开发功能，包括 source risk、risk-adjusted weight、overall sentiment score 和解释性输出。
- 负责整合 News、Reddit/Social、Government/Macro 三类数据源的功能边界，明确哪些数据是 asset-specific，哪些数据是 country/global macro context，避免系统在演示中产生误导性解释。
- 负责检查和规划整体数据处理链路，包括 API 入口、数据库 fallback、缓存逻辑、前端状态更新、数据为空时的用户提示和后续 data health check 方案。
- 负责推动 CrossSourceSentimentPage 的功能定义，包括 Dashboard 跳转入口、三类来源情绪对比、风险分数计算、权重分配和最终 overall score 展示。
- 负责设计 AI 风险分析的解释框架，将金融 NLP 情绪分析结果、数据覆盖度、来源类型和置信度组合成客户可理解的风险说明。
- 负责维护开发范围，确认 Government 数据不需要强行改造成资产级情绪，而应作为宏观政策/国家级信号参与整体解释。
- 负责团队任务分配与 Sprint 规划，使六名成员在 Sprint 2 和 Sprint 3 中保持相对均衡的工作量和责任，而不是简单按照前端/后端切分。
- 负责准备 Demo 叙事、PPT 结构、PM 部分讲稿、Retrospective 报告、Peer Evaluation 文案和客户汇报材料。
- 负责为后续 Demo 2 和 Final Demo 预留接口和文档方向，包括模型边界说明、数据证据追踪、风险模型限制、最终交付说明和客户可读的技术解释。

通过上述工作，本项目不仅完成了客户底座程序的理解与扩展，也建立了一个围绕 SafeCapitAI 继续开发的工程基础：既能支撑当前 Sprint Demo 的展示，也能继续推进到最终版本的风险解释、数据验证和反市场操纵分析模块。
