-- =========================================
-- Migration 002
-- Adds agent_scores table.
--
-- Unlike news_scores (per-article), this table stores AGGREGATE-level
-- agent judgments per (ticker, source_type, model_name, window_end).
--
-- Bridge.py reads from this table; the meta_learner ultimately consumes
-- the latest row per (ticker, source_type).
--
-- Idempotent: safe to re-run.
-- =========================================

BEGIN;

CREATE TABLE IF NOT EXISTS agent_scores (
    id BIGSERIAL PRIMARY KEY,
    ticker       TEXT NOT NULL,
    source_type  TEXT NOT NULL,        -- 'news' | 'social' | 'fundamentals'
    model_name   TEXT NOT NULL,        -- 'claude_agent_news_v1' etc.
    window_start TIMESTAMPTZ,
    window_end   TIMESTAMPTZ NOT NULL,
    sample_count INTEGER DEFAULT 0,
    score        NUMERIC(6,4) NOT NULL,
    confidence   NUMERIC(6,4) NOT NULL,
    key_drivers  JSONB,
    reasoning    TEXT,
    scored_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_agent_scores_source CHECK (source_type IN ('news','social','fundamentals')),
    CONSTRAINT uq_agent_scores_key UNIQUE (ticker, source_type, model_name, window_end)
);

CREATE INDEX IF NOT EXISTS idx_agent_scores_ticker_source
    ON agent_scores (ticker, source_type);

CREATE INDEX IF NOT EXISTS idx_agent_scores_window_end
    ON agent_scores (window_end DESC);

CREATE INDEX IF NOT EXISTS idx_agent_scores_model_name
    ON agent_scores (model_name);

COMMIT;
