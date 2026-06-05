-- ============================================================
-- Content schema: articles table for SEO insights/blog system
-- ============================================================

CREATE SCHEMA IF NOT EXISTS content;

CREATE TABLE IF NOT EXISTS content.articles (
    article_id    BIGSERIAL PRIMARY KEY,
    slug          TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    excerpt       TEXT,
    body_html     TEXT NOT NULL,
    cover_image   TEXT,
    author_name   TEXT NOT NULL DEFAULT 'SafeCapitAI Team',

    -- SEO fields
    meta_title    TEXT,
    meta_desc     TEXT,
    keywords      TEXT[],

    -- Categorization
    category      TEXT NOT NULL DEFAULT 'general',
    tags          TEXT[],

    -- Publishing workflow
    status        TEXT NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft', 'published', 'archived')),
    published_at  TIMESTAMPTZ,

    -- i18n
    language      TEXT NOT NULL DEFAULT 'en',

    -- Audit
    created_by    BIGINT,
    updated_by    BIGINT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_articles_published
    ON content.articles (status, published_at DESC)
    WHERE status = 'published';

CREATE INDEX IF NOT EXISTS idx_articles_slug
    ON content.articles (slug);

CREATE INDEX IF NOT EXISTS idx_articles_category
    ON content.articles (category)
    WHERE status = 'published';
