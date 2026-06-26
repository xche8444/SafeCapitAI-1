-- =========================================
-- News Analysis Module - Schema SQL
-- PostgreSQL / Neon
-- =========================================

BEGIN;

-- =========================================
-- 1. news_cache
-- 原始新闻缓存表
-- =========================================
CREATE TABLE IF NOT EXISTS news_cache (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(20) NOT NULL,
    source VARCHAR(255),
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    published_at TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    content_hash VARCHAR(128),

    -- 基本约束
    CONSTRAINT uq_news_cache_url UNIQUE (url)
);

-- 常用索引
CREATE INDEX IF NOT EXISTS idx_news_cache_ticker
    ON news_cache (ticker);

CREATE INDEX IF NOT EXISTS idx_news_cache_published_at
    ON news_cache (published_at DESC);

CREATE INDEX IF NOT EXISTS idx_news_cache_fetched_at
    ON news_cache (fetched_at DESC);

CREATE INDEX IF NOT EXISTS idx_news_cache_content_hash
    ON news_cache (content_hash);


-- =========================================
-- 2. news_scores
-- 单条新闻情感打分表
-- =========================================
CREATE TABLE IF NOT EXISTS news_scores (
    id BIGSERIAL PRIMARY KEY,
    cache_id BIGINT NOT NULL,
    model_name VARCHAR(100) NOT NULL,
    label VARCHAR(20) NOT NULL,
    score_pos NUMERIC(6,5),
    score_neg NUMERIC(6,5),
    score_neu NUMERIC(6,5),
    scored_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_news_scores_cache
        FOREIGN KEY (cache_id)
        REFERENCES news_cache (id)
        ON DELETE CASCADE,

    -- 同一条新闻 + 同一个模型，只保留一条结果
    CONSTRAINT uq_news_scores_cache_model UNIQUE (cache_id, model_name),

    -- 限制 label 取值
    CONSTRAINT chk_news_scores_label
        CHECK (label IN ('positive', 'negative', 'neutral'))
);

-- 常用索引
CREATE INDEX IF NOT EXISTS idx_news_scores_cache_id
    ON news_scores (cache_id);

CREATE INDEX IF NOT EXISTS idx_news_scores_model_name
    ON news_scores (model_name);

CREATE INDEX IF NOT EXISTS idx_news_scores_scored_at
    ON news_scores (scored_at DESC);


-- =========================================
-- 3. news_aggregate
-- 聚合结果快照表（供前端直接读取）
-- =========================================
CREATE TABLE IF NOT EXISTS news_aggregate (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(20) NOT NULL,
    total_score NUMERIC(8,5) NOT NULL,
    verdict VARCHAR(20) NOT NULL,
    article_count INTEGER NOT NULL DEFAULT 0,
    summary_text TEXT,
    snapshot_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- 限制 verdict 取值
    CONSTRAINT chk_news_aggregate_verdict
        CHECK (verdict IN ('positive', 'negative', 'neutral'))
);

-- 常用索引
CREATE INDEX IF NOT EXISTS idx_news_aggregate_ticker
    ON news_aggregate (ticker);

CREATE INDEX IF NOT EXISTS idx_news_aggregate_snapshot_time
    ON news_aggregate (snapshot_time DESC);

-- 如果希望同一个 ticker 在同一时刻只保留一个快照，可加唯一约束
CREATE UNIQUE INDEX IF NOT EXISTS uq_news_aggregate_ticker_snapshot
    ON news_aggregate (ticker, snapshot_time);

-- =========================================
-- 4. news_store
-- 永久历史新闻表（不会被 scheduler 清理）
-- 用于存储 FINSABER / HuggingFace 等批量导入的历史数据
-- =========================================
CREATE TABLE IF NOT EXISTS news_store (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(20) NOT NULL,
    source VARCHAR(255),
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    published_at TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    content_hash VARCHAR(128),

    CONSTRAINT uq_news_store_url UNIQUE (url)
);

CREATE INDEX IF NOT EXISTS idx_news_store_ticker
    ON news_store (ticker);

CREATE INDEX IF NOT EXISTS idx_news_store_published_at
    ON news_store (published_at DESC);

CREATE INDEX IF NOT EXISTS idx_news_store_content_hash
    ON news_store (content_hash);

COMMIT;