-- =========================================
-- Migration 001
-- Adds:
--   1. reddit_stock_posts table (new social source)
--   2. stocktwits_posts table (new social source, with user-labeled sentiment)
--   3. news_scores.reasoning column (LLM agent's text explanation)
--
-- Idempotent: safe to re-run.
-- =========================================

BEGIN;

-- =========================================
-- 1. reddit_stock_posts
-- =========================================
CREATE TABLE IF NOT EXISTS reddit_stock_posts (
    id BIGSERIAL PRIMARY KEY,
    post_id        TEXT NOT NULL,
    ticker         TEXT NOT NULL,
    subreddit      TEXT NOT NULL,
    author         TEXT,
    title          TEXT,
    selftext       TEXT,
    score          INTEGER DEFAULT 0,
    num_comments   INTEGER DEFAULT 0,
    url            TEXT,
    created_at     TIMESTAMPTZ,
    collected_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    clean_text     TEXT,
    normalized_text TEXT,

    CONSTRAINT uq_reddit_post_id UNIQUE (post_id)
);

CREATE INDEX IF NOT EXISTS idx_reddit_ticker
    ON reddit_stock_posts (ticker);

CREATE INDEX IF NOT EXISTS idx_reddit_created_at
    ON reddit_stock_posts (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_reddit_collected_at
    ON reddit_stock_posts (collected_at DESC);

CREATE INDEX IF NOT EXISTS idx_reddit_subreddit
    ON reddit_stock_posts (subreddit);


-- =========================================
-- 2. stocktwits_posts
--   sentiment_label = user-self-labeled "Bullish"/"Bearish"/NULL
--   This is GOLD: lets us evaluate VADER/agent against human labels.
-- =========================================
CREATE TABLE IF NOT EXISTS stocktwits_posts (
    id BIGSERIAL PRIMARY KEY,
    message_id      TEXT NOT NULL,
    ticker          TEXT NOT NULL,
    author          TEXT,
    body            TEXT,
    clean_text      TEXT,
    sentiment_label TEXT,
    like_count      INTEGER DEFAULT 0,
    reply_count     INTEGER DEFAULT 0,
    created_at      TIMESTAMPTZ,
    collected_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    normalized_text TEXT,

    CONSTRAINT uq_stocktwits_message_id UNIQUE (message_id),
    CONSTRAINT chk_stocktwits_sentiment
        CHECK (sentiment_label IS NULL OR sentiment_label IN ('Bullish', 'Bearish'))
);

CREATE INDEX IF NOT EXISTS idx_stocktwits_ticker
    ON stocktwits_posts (ticker);

CREATE INDEX IF NOT EXISTS idx_stocktwits_created_at
    ON stocktwits_posts (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_stocktwits_collected_at
    ON stocktwits_posts (collected_at DESC);

CREATE INDEX IF NOT EXISTS idx_stocktwits_sentiment
    ON stocktwits_posts (sentiment_label)
    WHERE sentiment_label IS NOT NULL;


-- =========================================
-- 3. news_scores.reasoning column
--   LLM agent's free-form explanation for the score.
--   FinBERT/VADER rows will have NULL here.
-- =========================================
ALTER TABLE news_scores
    ADD COLUMN IF NOT EXISTS reasoning TEXT;

COMMIT;
