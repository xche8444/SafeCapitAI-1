CREATE TABLE IF NOT EXISTS detected_patterns (
    id SERIAL PRIMARY KEY,
    ticker TEXT NOT NULL,
    pattern_name TEXT NOT NULL,
    pattern_family TEXT,
    direction TEXT,
    pattern_start_time TIMESTAMPTZ,
    pattern_end_time TIMESTAMPTZ,
    duration_bars INTEGER,
    duration_hours DOUBLE PRECISION,
    reference_time TIMESTAMPTZ,
    trend_before TEXT,
    trend_after TEXT,
    context_label TEXT,
    quality_note TEXT,
    score DOUBLE PRECISION,
    time_interval VARCHAR(5) NOT NULL DEFAULT '1h',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS detected_patterns_unique_interval
ON detected_patterns (
    ticker,
    pattern_name,
    pattern_start_time,
    pattern_end_time,
    reference_time,
    time_interval
);

CREATE INDEX IF NOT EXISTS idx_dp_ticker_interval
ON detected_patterns (ticker, time_interval);

CREATE TABLE IF NOT EXISTS pattern_context_last5 (
    id SERIAL PRIMARY KEY,
    ticker TEXT NOT NULL,
    overall_technical_context TEXT,
    explanation_text TEXT,
    context_window_end_time TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pattern_context_last5_ticker_time
ON pattern_context_last5 (ticker, context_window_end_time DESC);
