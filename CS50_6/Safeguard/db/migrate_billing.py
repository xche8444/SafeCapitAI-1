"""Billing schema migration for subscriptions, credits, and usage records.

Safe to run multiple times.

Usage:
    cd Safeguard
    python -m db.migrate_billing
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from db.connection import get_connection


def run() -> None:
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS app_users (
                id BIGSERIAL PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                auth_provider TEXT NOT NULL DEFAULT 'demo',
                auth_provider_user_id TEXT UNIQUE,
                display_name TEXT,
                password_hash TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute("ALTER TABLE app_users ADD COLUMN IF NOT EXISTS display_name TEXT")
        cur.execute("ALTER TABLE app_users ADD COLUMN IF NOT EXISTS password_hash TEXT")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                plan TEXT NOT NULL DEFAULT 'pro',
                status TEXT NOT NULL DEFAULT 'active',
                current_period_start TIMESTAMPTZ,
                current_period_end TIMESTAMPTZ,
                provider TEXT NOT NULL DEFAULT 'demo',
                provider_customer_id TEXT,
                provider_subscription_id TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_subscriptions_user_provider UNIQUE (user_id, provider)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS monthly_entitlements (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                entitlement_month CHAR(7) NOT NULL,
                technical_free_limit INTEGER NOT NULL DEFAULT 3,
                technical_free_used INTEGER NOT NULL DEFAULT 0,
                balance_sheet_free_limit INTEGER NOT NULL DEFAULT 3,
                balance_sheet_free_used INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_monthly_entitlements_user_month UNIQUE (user_id, entitlement_month)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS credit_wallets (
                user_id BIGINT PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE,
                balance INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS credit_transactions (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                module TEXT NOT NULL,
                credits_delta INTEGER NOT NULL,
                reason TEXT NOT NULL,
                request_key TEXT,
                metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_credit_transactions_request_key UNIQUE (request_key)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_usage (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                module TEXT NOT NULL,
                analysis_level TEXT NOT NULL DEFAULT 'basic',
                ticker TEXT NOT NULL,
                source TEXT NOT NULL,
                credits_charged INTEGER NOT NULL DEFAULT 0,
                used_free_allowance BOOLEAN NOT NULL DEFAULT FALSE,
                request_key TEXT,
                job_id TEXT,
                status TEXT NOT NULL DEFAULT 'completed',
                metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_analysis_usage_request_key UNIQUE (request_key)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_cache (
                id BIGSERIAL PRIMARY KEY,
                module TEXT NOT NULL,
                ticker TEXT NOT NULL,
                analysis_level TEXT NOT NULL DEFAULT 'basic',
                payload JSONB NOT NULL,
                source TEXT NOT NULL DEFAULT 'scheduler',
                computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                expires_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_analysis_cache_key UNIQUE (module, ticker, analysis_level)
            )
            """
        )

        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_analysis_usage_user_module_time
            ON analysis_usage (user_id, module, created_at DESC)
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_analysis_cache_lookup
            ON analysis_cache (module, ticker, analysis_level, expires_at)
            """
        )

        conn.commit()
        print("Billing migration complete.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    run()
