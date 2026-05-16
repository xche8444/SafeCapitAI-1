"""
# file: user_preference.py
# description: This script provides functions for managing user preferences,
# including setting, updating, and retrieving preferences.
# Date: 26-06-2025
"""

import os
import re
import json
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import Json, RealDictCursor
from typing import Any, Dict, Optional, Iterable, List
from .user_auth import get_user_id_from_token

# Load environment variables from .env file
load_dotenv()
from database.db_pool import get_conn, get_cursor, release_conn

def _open_conn():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SET TIME ZONE 'UTC';")
    conn.commit()
    return conn


def _ensure_dashboard_preferences_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS auth.user_dashboard_preferences (
                user_id INTEGER PRIMARY KEY REFERENCES auth.users(user_id) ON DELETE CASCADE,
                preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
    conn.commit()


MAX_USER_PORTFOLIOS = 5


def _ensure_portfolio_tables(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS auth.user_portfolios (
                portfolio_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES auth.users(user_id) ON DELETE CASCADE,
                name TEXT NOT NULL DEFAULT 'Default Portfolio',
                base_currency TEXT NOT NULL DEFAULT 'USD',
                reference_method TEXT NOT NULL DEFAULT 'daily_rebalanced',
                static_as_of_date DATE NULL,
                is_active BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_user_portfolios_user_id
            ON auth.user_portfolios (user_id, updated_at DESC)
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS auth.user_portfolio_holdings (
                portfolio_id TEXT NOT NULL REFERENCES auth.user_portfolios(portfolio_id) ON DELETE CASCADE,
                ticker TEXT NOT NULL,
                symbol TEXT NULL,
                name TEXT NULL,
                category TEXT NOT NULL DEFAULT 'stock',
                weight DOUBLE PRECISION NOT NULL DEFAULT 0,
                amount_usd DOUBLE PRECISION NULL,
                units DOUBLE PRECISION NULL,
                static_input_mode TEXT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (portfolio_id, category, ticker)
            )
            """
        )
        cur.execute("ALTER TABLE auth.user_portfolio_holdings ADD COLUMN IF NOT EXISTS units DOUBLE PRECISION NULL")
        cur.execute("ALTER TABLE auth.user_portfolio_holdings ADD COLUMN IF NOT EXISTS static_input_mode TEXT NULL")
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_user_portfolio_holdings_portfolio_id
            ON auth.user_portfolio_holdings (portfolio_id, sort_order)
            """
        )
    conn.commit()


# Function to update user preferences based on risk score and selected choices
def update_user_preference(access_token, selected_preference):
    conn = None
    cursor = None
    try:
        conn = _open_conn()
        cursor = conn.cursor()

        user_id = get_user_id_from_token(access_token)

        data = json.loads(selected_preference)

        risk_score = None
        try:
            scores = data.get("scores") or {}
            avg_score = scores.get("avgScore")
            if avg_score is not None and str(avg_score).strip() != "":
                risk_score = float(avg_score)
        except Exception:
            risk_score = None

        if risk_score is None:
            # Compatibility: newer frontend payloads may not send `scores.avgScore`.
            # Derive a coarse score from primary profile / answers[9].
            profile_hint = (
                data.get("primaryRiskProfile")
                or (data.get("answers") or {}).get("9")
                or ""
            )
            profile_hint = str(profile_hint).lower()
            if "low" in profile_hint or "defensive" in profile_hint:
                risk_score = 1.5
            elif "conservative" in profile_hint:
                risk_score = 2.1
            elif "moderate" in profile_hint:
                risk_score = 2.7
            elif "balanced" in profile_hint:
                risk_score = 3.1
            elif "high" in profile_hint or "growth" in profile_hint:
                risk_score = 4.0
            else:
                risk_score = 3.0

        # Clamp to known ranges to avoid lookup failures.
        try:
            risk_score = float(risk_score)
        except Exception as e:
            raise ValueError("Risk score is missing or invalid in the selected preferences.") from e
        risk_score = max(1.0, min(5.0, risk_score))
        

        # Get the risk profile ID based on the risk score
        print("Fetching risk profile ID based on risk score...")
        cursor.execute("""
                       SELECT profile_id FROM reference.risk_profiles 
                       WHERE %s between score_low AND score_high
                       """, (risk_score,))
        
        row = cursor.fetchone()
        if not row:
            cursor.execute(
                "SELECT profile_id FROM reference.risk_profiles WHERE name = 'Balanced' LIMIT 1"
            )
            row = cursor.fetchone()
        if not row:
            raise ValueError("No risk profiles configured in reference.risk_profiles.")
        profile_id = row[0]  # type: ignore
        assessed_at = data.get("completedAt", None)

        # Insert an entry to the user_questionnaire_results table
        print("Inserting user questionnaire result...")
        cursor.execute("""
                       INSERT INTO auth.user_questionnaire_results 
                       (user_id, risk_score, profile_id, selected_choices, assessed_at)
                       VALUES (%s, %s, %s, %s, %s)
                       RETURNING user_result_id
                       """, (user_id, risk_score, profile_id, selected_preference, assessed_at))
        
        user_result_id = cursor.fetchone()[0] # type: ignore

        # Check if the user already has a risk profile entry
        print("Checking if user risk profile already exists...")
        cursor.execute("""
                       SELECT user_id from auth.user_risk_profiles
                        WHERE user_id = %s
                        """, (user_id,))

        existing_user = cursor.fetchone()

        # If the user already has a risk profile, update it; otherwise, insert a new one
        print("Updating or inserting user risk profile...")
        if existing_user:
            cursor.execute("""
                           UPDATE auth.user_risk_profiles
                           SET risk_score = %s,
                           profile_id = %s,
                           result_id = %s,
                           last_updated_at = NOW()
                           WHERE user_id = %s
                           """, (risk_score, profile_id, user_result_id, user_id))
        else:
            cursor.execute("""
                           INSERT INTO auth.user_risk_profiles (user_id, risk_score, profile_id, result_id)
                           VALUES (%s, %s, %s, %s)
                           """, (user_id, risk_score, profile_id, user_result_id))
        
        # Update user asset preferences (supports crypto, stocks, forex, futures)
        # Uses extended reference.cryptocurrencies table with category column
        # Format from frontend: ["Bitcoin (BTC) - Crypto", "Apple Inc. (AAPL) - Stock", ...]
        selected_assets_raw = data["answers"].get("10", [])
        print("Selected assets:", selected_assets_raw)

        if selected_assets_raw:
            # Parse asset selections - extract ticker and name from format "Name (TICKER) - Category"
            # Also support legacy format "Name (TICKER)" for backward compatibility
            selected_tickers = []
            selected_names = []
            for asset_str in selected_assets_raw:
                if isinstance(asset_str, str):
                    # Extract ticker from parenthesis: "Bitcoin (BTC) - Crypto" -> "BTC"
                    ticker_match = re.search(r'\(([^)]+)\)', asset_str)
                    if ticker_match:
                        # Get the LAST ticker if multiple parentheses exist
                        # "Alphabet Inc. (Google) (GOOGL) - Stock" -> "GOOGL"
                        all_tickers = re.findall(r'\(([^)]+)\)', asset_str)
                        ticker = all_tickers[-1].strip().upper()
                        selected_tickers.append(ticker)
                    
                    # Also extract name before the first parenthesis as fallback
                    # "Bitcoin (BTC) - Crypto" -> "BITCOIN"
                    name_part = asset_str.split("(")[0].strip().upper()
                    selected_names.append(name_part)
            
            print("Parsed asset tickers:", selected_tickers)
            print("Parsed asset names (fallback):", selected_names)
            
            # Validate assets against extended cryptocurrencies table
            # Priority 1: Match by ticker (more reliable for stocks with complex names)
            # Priority 2: Match by name (for assets without clear ticker)
            print("Validating selected assets...")
            cursor.execute("""
                           SELECT crypto_id, name, symbol_binance, category 
                           FROM reference.cryptocurrencies 
                           WHERE (UPPER(symbol_binance) = ANY(%s) OR UPPER(name) = ANY(%s)) 
                           AND is_active = TRUE
                           """, (selected_tickers, selected_names,))
            valid_assets = cursor.fetchall()
            
            if not valid_assets:
                raise ValueError("No valid assets found in the selected preferences.")
            
            valid_crypto_ids = [asset[0] for asset in valid_assets]
            print(f"Found {len(valid_crypto_ids)} valid assets:", 
                  [(asset[1], asset[2], asset[3]) for asset in valid_assets])
            
            # Check if the user already has coin preferences (reuse existing table)
            print("Checking if user coin preferences already exist...")
            cursor.execute("""
                           SELECT crypto_id FROM auth.user_coin_preferences
                           WHERE user_id = %s
                           AND is_active = TRUE
                           """, (user_id,))
            
            existing_prefs = cursor.fetchall()
            existing_crypto_ids = [pref[0] for pref in existing_prefs]
            
            if not existing_prefs:
                print("No existing preferences found for user, inserting new ones...")
                # Insert all valid assets
                for crypto_id in valid_crypto_ids:
                    print(f"Inserting new preference for user {user_id} and crypto_id {crypto_id}...")
                    cursor.execute("""
                                   INSERT INTO auth.user_coin_preferences (user_id, crypto_id)
                                   VALUES (%s, %s)
                                   ON CONFLICT (user_id, crypto_id) 
                                   DO UPDATE SET is_active = TRUE, last_updated_at = NOW()
                                   """, (user_id, crypto_id))
            else:
                print("Existing preferences found for user, updating...")
                # Reactivate assets that are selected again
                prefs_to_reactivate = set(valid_crypto_ids) & set(existing_crypto_ids)
                if prefs_to_reactivate:
                    print(f"Reactivating preferences {prefs_to_reactivate} for user {user_id}...")
                    cursor.execute("""
                                UPDATE auth.user_coin_preferences
                                SET is_active = TRUE, last_updated_at = NOW()
                                WHERE user_id = %s AND crypto_id = ANY(%s)
                                """, (user_id, list(prefs_to_reactivate)))
                
                # Insert new assets that are not already in the user's preferences
                prefs_to_add = set(valid_crypto_ids) - set(existing_crypto_ids)
                for crypto_id in prefs_to_add:
                    print(f"Inserting new preference for user {user_id} and crypto_id {crypto_id}...")
                    cursor.execute("""
                                INSERT INTO auth.user_coin_preferences (user_id, crypto_id)
                                VALUES (%s, %s)
                                ON CONFLICT (user_id, crypto_id) 
                                DO UPDATE SET is_active = TRUE, last_updated_at = NOW()
                                """, (user_id, crypto_id))
                
                # Deactivate assets that are no longer selected
                prefs_to_deactivate = set(existing_crypto_ids) - set(valid_crypto_ids)
                if prefs_to_deactivate:
                    print(f"Deactivating preferences {prefs_to_deactivate} for user {user_id}...")
                    cursor.execute("""
                                UPDATE auth.user_coin_preferences
                                SET is_active = FALSE, last_updated_at = NOW()
                                WHERE user_id = %s AND crypto_id = ANY(%s)
                                """, (user_id, list(prefs_to_deactivate)))
        
        conn.commit()
        print("User preferences updated successfully.")
        
        return {"success": True, "message": "User preferences updated successfully."}

    except Exception as e:
        print(f"Error during updating user preference: {e}")
        return {"success": False, "message": str(e)}
    
    finally:
        if 'cursor' in locals() and cursor:
            cursor.close()
        if 'conn' in locals() and conn:
            release_conn(conn)


# Function to retrieve user preferences based on user's JWT token
def get_user_preferences(access_token):
    conn = None
    cursor = None
    try:
        conn = _open_conn()
        cursor = conn.cursor()

        user_id = get_user_id_from_token(access_token)

        # Set the timezone to UTC
        print("Setting timezone to UTC...")
        cursor.execute("SET TIME ZONE 'UTC';")

        cursor.execute("""
            SELECT selected_choices
            FROM auth.user_questionnaire_results qr,
            auth.user_risk_profiles urp
            WHERE qr.user_id = urp.user_id
            AND qr.user_result_id = urp.result_id
            AND qr.profile_id = urp.profile_id
            AND qr.user_id = %s
            ORDER BY qr.created_at DESC
            LIMIT 1""", (user_id,))
        
        preferences = cursor.fetchone()
        if not preferences:
            print("No user preferences found.")
            return {"success": False, "message": "No user preferences found."}
        pref = preferences[0]
        if isinstance(pref, str):
            try:
                pref = json.loads(pref)
            except Exception:
                return {"success": False, "message": "Invalid preference JSON stored."}
        print("User preferences retrieved successfully.")
        return {"success": True, "message":"User preferences found.", "preferences": preferences[0]}

                    
    except Exception as e:
        print(f"Error during retrieving user preferences: {e}")
        return {"success": False, "message": str(e)} 
    finally:
        if 'cursor' in locals() and cursor:
            cursor.close()
        if 'conn' in locals() and conn:
            release_conn(conn)   

_ALLOWED_DASHBOARD_KEYS = {
    "default_exchange",
    "default_timeframe",
    "theme",
    "layout",
    "widgets_order",
    "filters",
    "portfolio_name",
    "portfolio_base_currency",
    "portfolio_reference_method",
    "portfolio_holdings",
    "portfolio_collection",
    "portfolio_active_id",
    "portfolio_custom_stress_scenarios",
    "portfolio_updated_at",
}
def set_dashboard_preference(access_token:str, prefs: Dict[str, Any]) -> Dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn =_open_conn()
        _ensure_dashboard_preferences_table(conn)
        cursor = conn.cursor()
        user_id = get_user_id_from_token(access_token)
        clean_prefs = {k: v for k, v in (prefs or {}).items() if k in _ALLOWED_DASHBOARD_KEYS}
        if not clean_prefs:
            return {"success": False, "message": "No valid dashboard preference fields provided."}
        cursor.execute(
            """
            SELECT preferences
            FROM auth.user_dashboard_preferences
            WHERE user_id = %s
            """,
            (user_id,)
        )
        row = cursor.fetchone()

        if row:
            current = row[0] or {}
            if not isinstance(current, dict):
                current = {}
            current.update(clean_prefs)

            cursor.execute(
                """
                UPDATE auth.user_dashboard_preferences
                SET preferences = %s, last_updated_at = NOW()
                WHERE user_id = %s
                """,
                (Json(current), user_id),
            )
        else:
            cursor.execute(
                """
                INSERT INTO auth.user_dashboard_preferences (user_id, preferences)
                VALUES (%s, %s)
                """,
                (user_id, Json(clean_prefs)),
            )
        conn.commit()
        return {"success": True, "message": "Dashboard preferences saved."}
    except Exception as e:
        if conn:
            conn.rollback()
        print(F"Error saving dashboard preferences: {e}")
        return {"success": False, "message": str(e)}
    finally:
        if cursor: cursor.close()
        if conn: release_conn(conn)

def get_dashboard_preferences(access_token: str) -> Dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = _open_conn()
        _ensure_dashboard_preferences_table(conn)
        cursor = conn.cursor()
        user_id = get_user_id_from_token(access_token)
        cursor.execute(
            """
            SELECT preferences
            FROM auth.user_dashboard_preferences
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if row:
            return {"success": True,  "preferences": row[0] or {}}
        else:
            return {"success": False, "preferences": {}}
    except Exception as e:
        print(f"Error fetching dashboard preferences: {e}")
        return {"success": False, "message": str(e)}
    finally:
        if cursor: cursor.close()
        if conn: release_conn(conn)


def _portfolio_to_summary(portfolio: Dict[str, Any]) -> Dict[str, Any]:
    holdings = portfolio.get("holdings") or []
    return {
        "portfolio_id": portfolio.get("portfolio_id"),
        "name": portfolio.get("name") or "Default Portfolio",
        "base_currency": portfolio.get("base_currency") or "USD",
        "reference_method": portfolio.get("reference_method") or "daily_rebalanced",
        "static_as_of_date": portfolio.get("static_as_of_date"),
        "asset_count": len([item for item in holdings if str((item or {}).get("category") or "").lower() != "cash"]),
        "created_at": portfolio.get("created_at"),
        "updated_at": portfolio.get("updated_at"),
    }


def _dashboard_portfolio_snapshot(portfolios: List[Dict[str, Any]], active_id: str) -> Dict[str, Any]:
    active = next((item for item in portfolios if item.get("portfolio_id") == active_id), portfolios[0] if portfolios else {})
    return {
        "portfolio_name": active.get("name") or "Default Portfolio",
        "portfolio_base_currency": active.get("base_currency") or "USD",
        "portfolio_reference_method": active.get("reference_method") or "daily_rebalanced",
        "portfolio_holdings": [],
        "portfolio_collection": [_portfolio_to_summary(item) for item in portfolios],
        "portfolio_active_id": active_id,
        "portfolio_updated_at": active.get("updated_at"),
    }


def _load_normalized_portfolios(conn, user_id: int) -> List[Dict[str, Any]]:
    _ensure_portfolio_tables(conn)
    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT portfolio_id, name, base_currency, reference_method, static_as_of_date,
                   is_active, created_at, updated_at
            FROM auth.user_portfolios
            WHERE user_id = %s
            ORDER BY created_at ASC, updated_at ASC
            """,
            (user_id,),
        )
        rows = cursor.fetchall() or []
        if not rows:
            return []

        portfolio_ids = [row["portfolio_id"] for row in rows]
        cursor.execute(
            """
            SELECT portfolio_id, ticker, symbol, name, category, weight, amount_usd, units, static_input_mode, sort_order
            FROM auth.user_portfolio_holdings
            WHERE portfolio_id = ANY(%s)
            ORDER BY sort_order ASC, ticker ASC
            """,
            (portfolio_ids,),
        )
        holding_rows = cursor.fetchall() or []

    holdings_by_portfolio: Dict[str, List[Dict[str, Any]]] = {portfolio_id: [] for portfolio_id in portfolio_ids}
    for holding in holding_rows:
        holdings_by_portfolio.setdefault(holding["portfolio_id"], []).append(
            {
                "ticker": holding.get("ticker"),
                "symbol": holding.get("symbol"),
                "name": holding.get("name"),
                "category": holding.get("category") or "stock",
                "weight": float(holding.get("weight") or 0.0),
                "amount_usd": float(holding.get("amount_usd") or 0.0),
                "units": float(holding.get("units") or 0.0),
                "static_input_mode": holding.get("static_input_mode"),
            }
        )

    portfolios: List[Dict[str, Any]] = []
    for row in rows:
        static_date = row.get("static_as_of_date")
        created_at = row.get("created_at")
        updated_at = row.get("updated_at")
        portfolios.append(
            {
                "portfolio_id": row.get("portfolio_id"),
                "name": row.get("name") or "Default Portfolio",
                "base_currency": row.get("base_currency") or "USD",
                "reference_method": row.get("reference_method") or "daily_rebalanced",
                "static_as_of_date": static_date.isoformat() if hasattr(static_date, "isoformat") else static_date,
                "holdings": holdings_by_portfolio.get(row.get("portfolio_id"), []),
                "is_active": bool(row.get("is_active")),
                "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
                "updated_at": updated_at.isoformat() if hasattr(updated_at, "isoformat") else updated_at,
            }
        )
    return portfolios


def _upsert_normalized_portfolio(conn, user_id: int, portfolio: Dict[str, Any]) -> None:
    _ensure_portfolio_tables(conn)
    holdings = portfolio.get("holdings") or []
    with conn.cursor() as cursor:
        cursor.execute("UPDATE auth.user_portfolios SET is_active = FALSE WHERE user_id = %s", (user_id,))
        cursor.execute(
            """
            INSERT INTO auth.user_portfolios (
                portfolio_id, user_id, name, base_currency, reference_method,
                static_as_of_date, is_active, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, TRUE, COALESCE(%s::timestamptz, NOW()), NOW())
            ON CONFLICT (portfolio_id) DO UPDATE SET
                name = EXCLUDED.name,
                base_currency = EXCLUDED.base_currency,
                reference_method = EXCLUDED.reference_method,
                static_as_of_date = EXCLUDED.static_as_of_date,
                is_active = TRUE,
                updated_at = NOW()
            """,
            (
                portfolio.get("portfolio_id"),
                user_id,
                portfolio.get("name") or "Default Portfolio",
                portfolio.get("base_currency") or "USD",
                portfolio.get("reference_method") or "daily_rebalanced",
                portfolio.get("static_as_of_date"),
                portfolio.get("created_at"),
            ),
        )
        cursor.execute(
            "DELETE FROM auth.user_portfolio_holdings WHERE portfolio_id = %s",
            (portfolio.get("portfolio_id"),),
        )
        for index, holding in enumerate(holdings):
            ticker = str(holding.get("ticker") or holding.get("symbol") or "").upper()
            if not ticker:
                continue
            cursor.execute(
                """
                INSERT INTO auth.user_portfolio_holdings (
                    portfolio_id, ticker, symbol, name, category, weight, amount_usd, units, static_input_mode, sort_order
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (portfolio_id, category, ticker) DO UPDATE SET
                    symbol = EXCLUDED.symbol,
                    name = EXCLUDED.name,
                    weight = EXCLUDED.weight,
                    amount_usd = EXCLUDED.amount_usd,
                    units = EXCLUDED.units,
                    static_input_mode = EXCLUDED.static_input_mode,
                    sort_order = EXCLUDED.sort_order
                """,
                (
                    portfolio.get("portfolio_id"),
                    ticker,
                    holding.get("symbol"),
                    holding.get("name") or ticker,
                    str(holding.get("category") or "stock").lower(),
                    float(holding.get("weight") or 0.0),
                    holding.get("amount_usd"),
                    holding.get("units"),
                    holding.get("static_input_mode"),
                    index,
                ),
            )
    conn.commit()


def _set_active_normalized_portfolio(conn, user_id: int, portfolio_id: str) -> bool:
    _ensure_portfolio_tables(conn)
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM auth.user_portfolios WHERE user_id = %s AND portfolio_id = %s",
            (user_id, portfolio_id),
        )
        if cursor.fetchone() is None:
            return False
        cursor.execute("UPDATE auth.user_portfolios SET is_active = FALSE WHERE user_id = %s", (user_id,))
        cursor.execute(
            """
            UPDATE auth.user_portfolios
            SET is_active = TRUE, updated_at = NOW()
            WHERE user_id = %s AND portfolio_id = %s
            """,
            (user_id, portfolio_id),
        )
    conn.commit()
    return True


def _delete_normalized_portfolio(conn, user_id: int, portfolio_id: str) -> bool:
    _ensure_portfolio_tables(conn)
    with conn.cursor() as cursor:
        cursor.execute(
            "DELETE FROM auth.user_portfolios WHERE user_id = %s AND portfolio_id = %s",
            (user_id, portfolio_id),
        )
        deleted = cursor.rowcount > 0
    conn.commit()
    return deleted


def get_portfolio_definition(access_token: str) -> Dict[str, Any]:
    conn = None
    try:
        conn = _open_conn()
        user_id = get_user_id_from_token(access_token)
        normalized_portfolios = _load_normalized_portfolios(conn, user_id)
        if normalized_portfolios:
            active = next((item for item in normalized_portfolios if item.get("is_active")), normalized_portfolios[0])
            return {
                "success": True,
                "portfolio": active,
                "portfolios": normalized_portfolios,
                "active_portfolio_id": active.get("portfolio_id"),
            }
    except Exception as e:
        print(f"Error fetching normalized portfolio definition: {e}")
    finally:
        if conn:
            release_conn(conn)

    dashboard = get_dashboard_preferences(access_token)
    preferences = dashboard.get("preferences") if dashboard.get("success") else {}
    if not isinstance(preferences, dict):
        preferences = {}

    portfolios = preferences.get("portfolio_collection") or []
    if not isinstance(portfolios, list):
        portfolios = []

    if not portfolios:
        legacy = {
            "portfolio_id": "default",
            "name": preferences.get("portfolio_name") or "Default Portfolio",
            "base_currency": preferences.get("portfolio_base_currency") or "USD",
            "reference_method": preferences.get("portfolio_reference_method") or "daily_rebalanced",
            "holdings": preferences.get("portfolio_holdings") or [],
            "updated_at": preferences.get("portfolio_updated_at"),
        }
        portfolios = [legacy]

    active_id = preferences.get("portfolio_active_id") or portfolios[0].get("portfolio_id") or "default"
    portfolio = next((item for item in portfolios if item.get("portfolio_id") == active_id), portfolios[0])
    migration_conn = None
    try:
        if portfolios and any((item.get("holdings") or []) for item in portfolios):
            migration_conn = _open_conn()
            user_id = get_user_id_from_token(access_token)
            for item in portfolios[:MAX_USER_PORTFOLIOS]:
                _upsert_normalized_portfolio(migration_conn, user_id, item)
            _set_active_normalized_portfolio(migration_conn, user_id, active_id)
            set_dashboard_preference(access_token, _dashboard_portfolio_snapshot(portfolios[:MAX_USER_PORTFOLIOS], active_id))
    except Exception as e:
        print(f"Error migrating legacy portfolio definition: {e}")
    finally:
        try:
            if migration_conn:
                release_conn(migration_conn)
        except Exception:
            pass
    return {"success": True, "portfolio": portfolio, "portfolios": portfolios, "active_portfolio_id": portfolio.get("portfolio_id")}


def set_portfolio_definition(access_token: str, portfolio: Dict[str, Any]) -> Dict[str, Any]:
    current = get_portfolio_definition(access_token)
    portfolios = current.get("portfolios") or []
    active_id = (portfolio or {}).get("active_portfolio_id") or (portfolio or {}).get("portfolio_id") or current.get("active_portfolio_id") or "default"

    if (portfolio or {}).get("switch_only"):
        conn = None
        try:
            conn = _open_conn()
            user_id = get_user_id_from_token(access_token)
            normalized = _load_normalized_portfolios(conn, user_id)
            if normalized:
                if not _set_active_normalized_portfolio(conn, user_id, active_id):
                    return {"success": False, "message": "Portfolio was not found."}
                refreshed = _load_normalized_portfolios(conn, user_id)
                set_dashboard_preference(access_token, _dashboard_portfolio_snapshot(refreshed, active_id))
                return {"success": True, "message": "Portfolio switched."}
        except Exception as e:
            if conn:
                conn.rollback()
            return {"success": False, "message": str(e)}
        finally:
            if conn:
                release_conn(conn)
        return set_dashboard_preference(access_token, {"portfolio_active_id": active_id})

    if (portfolio or {}).get("delete_only"):
        portfolio_id = (portfolio or {}).get("portfolio_id")
        if not portfolio_id:
            return {"success": False, "message": "Portfolio id is required."}
        if len(portfolios) <= 1:
            return {"success": False, "message": "At least one portfolio is required."}
        if not any(item.get("portfolio_id") == portfolio_id for item in portfolios):
            return {"success": False, "message": "Portfolio was not found."}

        next_active_id = current.get("active_portfolio_id")
        if next_active_id == portfolio_id:
            next_active_id = next((item.get("portfolio_id") for item in portfolios if item.get("portfolio_id") != portfolio_id), None)

        conn = None
        try:
            conn = _open_conn()
            user_id = get_user_id_from_token(access_token)
            deleted = _delete_normalized_portfolio(conn, user_id, portfolio_id)
            if not deleted:
                remaining = [item for item in portfolios if item.get("portfolio_id") != portfolio_id]
                for item in remaining[:MAX_USER_PORTFOLIOS]:
                    _upsert_normalized_portfolio(conn, user_id, item)
                if next_active_id:
                    _set_active_normalized_portfolio(conn, user_id, next_active_id)
                refreshed = _load_normalized_portfolios(conn, user_id) or remaining
                set_dashboard_preference(access_token, _dashboard_portfolio_snapshot(refreshed, next_active_id))
                return {"success": True, "message": "Portfolio deleted."}
            if next_active_id:
                _set_active_normalized_portfolio(conn, user_id, next_active_id)
            refreshed = _load_normalized_portfolios(conn, user_id)
            set_dashboard_preference(access_token, _dashboard_portfolio_snapshot(refreshed, next_active_id))
            return {"success": True, "message": "Portfolio deleted."}
        except Exception as e:
            if conn:
                conn.rollback()
            return {"success": False, "message": str(e)}
        finally:
            if conn:
                release_conn(conn)

    portfolio_id = (portfolio or {}).get("portfolio_id") or active_id
    normalized = {
        "portfolio_id": portfolio_id,
        "name": (portfolio or {}).get("name") or "Default Portfolio",
        "base_currency": (portfolio or {}).get("base_currency") or "USD",
        "reference_method": (portfolio or {}).get("reference_method") or "daily_rebalanced",
        "holdings": (portfolio or {}).get("holdings") or [],
        "static_as_of_date": (portfolio or {}).get("static_as_of_date"),
        "created_at": (portfolio or {}).get("created_at"),
        "updated_at": (portfolio or {}).get("updated_at"),
    }
    updated = []
    replaced = False
    for item in portfolios:
        if item.get("portfolio_id") == portfolio_id:
            updated.append(normalized)
            replaced = True
        else:
            updated.append(item)
    if not replaced:
        if len(updated) >= MAX_USER_PORTFOLIOS:
            return {"success": False, "message": f"Portfolio limit reached. You can create up to {MAX_USER_PORTFOLIOS} portfolios."}
        updated.append(normalized)

    conn = None
    try:
        conn = _open_conn()
        user_id = get_user_id_from_token(access_token)
        for item in updated[:MAX_USER_PORTFOLIOS]:
            _upsert_normalized_portfolio(conn, user_id, item)
        _set_active_normalized_portfolio(conn, user_id, portfolio_id)
        refreshed = _load_normalized_portfolios(conn, user_id)
        set_dashboard_preference(access_token, _dashboard_portfolio_snapshot(refreshed, portfolio_id))
        return {"success": True, "message": "Portfolio definition saved."}
    except Exception as e:
        if conn:
            conn.rollback()
        return {"success": False, "message": str(e)}
    finally:
        if conn:
            release_conn(conn)


def get_portfolio_custom_stress_scenarios(access_token: str) -> Dict[str, Any]:
    dashboard = get_dashboard_preferences(access_token)
    preferences = dashboard.get("preferences") if dashboard.get("success") else {}
    if not isinstance(preferences, dict):
        preferences = {}
    scenarios = preferences.get("portfolio_custom_stress_scenarios") or []
    if not isinstance(scenarios, list):
        scenarios = []
    return {"success": True, "scenarios": scenarios}


def set_portfolio_custom_stress_scenarios(access_token: str, scenarios: List[Dict[str, Any]]) -> Dict[str, Any]:
    payload = {
        "portfolio_custom_stress_scenarios": scenarios or [],
    }
    return set_dashboard_preference(access_token, payload)
_ALLOWED_COMPONENT_KEYS: Iterable[str] = (
    "price_trend",
    "volume_heatmap",
    "rsi",
    "moving_average",
    "news_sentiment"
)
_ALLOWED_COMPONENT_SETTING_KEYS = {
    "visible",
    "position",
    "span",
    "indicators",
    "params",
    "filters"
}

def set_component_preferences(access_token:str, component_key:str, settings:Dict[str, Any]) -> Dict[str, Any]:
    conn = None
    cursor = None
    try:
        if component_key not in _ALLOWED_COMPONENT_KEYS:
            return {"success": False, "message": f"Unkown component_key '{component_key}'."}
        clean_settings = {k: v for k,v in (settings or {}).items() if k in _ALLOWED_COMPONENT_SETTING_KEYS}
        if not clean_settings:
            return {"success": False, "message": "No vaild component setting fields provided."}
        conn = _open_conn()
        cursor = conn.cursor()

        user_id = get_user_id_from_token(access_token)

        cursor.execute(
            """
            SELECT settings
            FROM auth.user_component_preferences
            WHERE user_id = %s AND component_key = %s
            """,
            (user_id, component_key),
        )
        row = cursor.fetchone()

        if row:
            current = row[0] or {}
            if not isinstance(current, dict):
                current = {}
            current.update(clean_settings)

            cursor.execute(
                """
                UPDATE auth.user_component_preferences
                SET settings = %s
                WHERE user_id = %s AND component_key = %s
                """,
                (Json(current), user_id, component_key),
            )
        else:
            cursor.execute(
                """
                INSERT INTO auth.user_component_preferences (user_id, component_key, settings)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id, component_key) DO UPDATE SET settings = EXCLUDED.settings
                """,
                (user_id, component_key, Json(clean_settings)),
            )
        conn.commit()
        return {"success": True, "message": "Component preferences saved."}
    except Exception as e:
        if conn: conn.rollback()
        print(f"Error saving component preferences: {e}")
        return {"success": False, "message": str(e)}
    finally:
        if cursor:
            cursor.close()
        if conn:
            release_conn(conn)
def get_component_preferences(access_token:str, component_key:Optional[str]=None) -> Dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = _open_conn()
        cursor = conn.cursor()
        user_id = get_user_id_from_token(access_token)

        if component_key:
            cursor.execute(
                """
                SELECT settings
                FROM auth.user_component_preferences
                WHERE user_id = %s AND component_key = %s
                """,
                (user_id, component_key),
            )
            row = cursor.fetchone()
            if row:
                return {"success": True, "settings": row[0] or {}}
            else:
                return {"success": True, "settings": {}}
        else:
            cursor.execute(
                """
                SELECT component_key, settings
                FROM auth.user_component_preferences
                WHERE user_id = %s
                """,
                (user_id,),
            )
            rows = cursor.fetchall() or {}
            res = {rk: st or {} for rk, st in rows}
            return {"success": True, "settings":res}
    except Exception as e:
        print(f"Error fetching component preferences: {e}")
        return {"success": False, "message": str(e)}
    finally:
        if cursor: cursor.close()
        if conn: release_conn(conn)


_CATEGORY_ALIASES = {
    "crypto": "crypto",
    "cryptocurrency": "crypto",
    "stock": "stock",
    "stocks": "stock",
    "equity": "stock",
    "equities": "stock",
    "forex": "forex",
    "fx": "forex",
    "currency": "forex",
    "currencies": "forex",
    "futures": "futures",
    "future": "futures",
    "commodity": "futures",
    "commodities": "futures",
}

_COMMODITY_ALIASES = {
    "gold": {"ticker": "XAU/USD", "symbol": "XAUUSD", "name": "Gold Futures", "category": "futures"},
    "xau": {"ticker": "XAU/USD", "symbol": "XAUUSD", "name": "Gold Futures", "category": "futures"},
    "xauusd": {"ticker": "XAU/USD", "symbol": "XAUUSD", "name": "Gold Futures", "category": "futures"},
    "xau/usd": {"ticker": "XAU/USD", "symbol": "XAUUSD", "name": "Gold Futures", "category": "futures"},
    "bullion": {"ticker": "XAU/USD", "symbol": "XAUUSD", "name": "Gold Futures", "category": "futures"},
}

_CRYPTO_NAMES = {
    "BTC": "Bitcoin",
    "ETH": "Ethereum",
    "SOL": "Solana",
    "XRP": "XRP",
    "DOGE": "Dogecoin",
    "BNB": "BNB",
    "ADA": "Cardano",
    "AVAX": "Avalanche",
    "LINK": "Chainlink",
}

_FOREX_CURRENCIES = {
    "USD": "U.S. Dollar",
    "CAD": "Canadian Dollar",
    "JPY": "Japanese Yen",
    "EUR": "Euro",
    "GBP": "British Pound",
    "CHF": "Swiss Franc",
    "AUD": "Australian Dollar",
    "NZD": "New Zealand Dollar",
}


def _normalize_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def normalize_market_category(category: Optional[str]) -> Optional[str]:
    normalized = _normalize_text(category).lower()
    if not normalized:
        return None
    return _CATEGORY_ALIASES.get(normalized, normalized)


def _normalize_search_token(value: Optional[str]) -> str:
    token = _normalize_text(value).upper()
    token = token.replace("CRYPTO:", "").replace("FOREX:", "")
    token = token.replace("X:", "").replace("C:", "")
    return token


def _normalize_alnum(value: Optional[str]) -> str:
    return re.sub(r"[^A-Z0-9]", "", _normalize_search_token(value))


def _looks_like_forex_pair(value: str) -> bool:
    compact = _normalize_alnum(value)
    return len(compact) == 6 and compact.isalpha()


def _format_forex_pair(value: str) -> tuple[str, str]:
    compact = _normalize_alnum(value)
    return f"{compact[:3]}/{compact[3:]}", compact


def infer_asset_category(query: Optional[str], category: Optional[str] = None) -> Optional[str]:
    normalized_category = normalize_market_category(category)
    if normalized_category:
        return normalized_category

    normalized = _normalize_search_token(query)
    compact = _normalize_alnum(query)
    lowered = _normalize_text(query).lower()

    if lowered in _COMMODITY_ALIASES:
        return "futures"
    if _looks_like_forex_pair(normalized):
        return "forex"
    if compact.endswith(("USDT", "USDC", "USD", "BTC", "ETH")) and len(compact) >= 5:
        return "crypto"
    if compact in _CRYPTO_NAMES:
        return "crypto"
    if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,5}", normalized):
        return "stock"
    return "stock"


def _build_watchlist_candidate(
    ticker: Optional[str],
    *,
    category: Optional[str] = None,
    name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    raw = _normalize_text(ticker or name)
    if not raw:
        return None

    inferred_category = infer_asset_category(raw, category)
    compact = _normalize_alnum(raw)
    lowered = raw.lower()

    if lowered in _COMMODITY_ALIASES:
        commodity = _COMMODITY_ALIASES[lowered]
        return {
            "ticker": commodity["ticker"],
            "symbol": commodity["symbol"],
            "lookup_symbols": [commodity["ticker"], commodity["symbol"]],
            "name": name or commodity["name"],
            "category": commodity["category"],
        }

    if inferred_category == "forex" and _looks_like_forex_pair(raw):
        display_ticker, compact_symbol = _format_forex_pair(raw)
        base, quote = compact_symbol[:3], compact_symbol[3:]
        display_name = name or f"{_FOREX_CURRENCIES.get(base, base)} / {_FOREX_CURRENCIES.get(quote, quote)}"
        return {
            "ticker": display_ticker,
            "symbol": compact_symbol,
            "lookup_symbols": [display_ticker, compact_symbol],
            "name": display_name,
            "category": "forex",
        }

    if inferred_category == "crypto":
        base_symbol = compact
        if compact.endswith(("USDT", "USDC", "USD")) and len(compact) > 4:
            base_symbol = re.sub(r"(USDT|USDC|USD)$", "", compact)
        display_name = name or _CRYPTO_NAMES.get(base_symbol, base_symbol)
        lookup_symbols = [compact, base_symbol, f"{base_symbol}USD", f"{base_symbol}USDT"]
        return {
            "ticker": base_symbol,
            "symbol": compact or base_symbol,
            "lookup_symbols": [symbol for symbol in lookup_symbols if symbol],
            "name": display_name,
            "category": "crypto",
        }

    if inferred_category == "futures":
        return {
            "ticker": compact or raw.upper(),
            "symbol": compact or raw.upper(),
            "lookup_symbols": [compact or raw.upper()],
            "name": name or raw.strip(),
            "category": "futures",
        }

    return {
        "ticker": compact or raw.upper(),
        "symbol": compact or raw.upper(),
        "lookup_symbols": [compact or raw.upper()],
        "name": name or raw.strip(),
        "category": inferred_category or "stock",
    }


def _serialize_watchlist_asset(row: Dict[str, Any]) -> Dict[str, Any]:
    selected_at = row.get("selected_at")
    last_updated_at = row.get("last_updated_at")
    return {
        "crypto_id": row.get("crypto_id"),
        "name": row.get("name"),
        "ticker": row.get("ticker") or row.get("symbol_binance"),
        "category": row.get("category"),
        "selected_at": selected_at.isoformat() if hasattr(selected_at, "isoformat") else selected_at,
        "last_updated_at": last_updated_at.isoformat() if hasattr(last_updated_at, "isoformat") else last_updated_at,
        "reference_is_active": row.get("reference_is_active", row.get("is_active")),
    }


def _dedupe_assets(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    deduped: Dict[str, Dict[str, Any]] = {}
    for item in items:
        key = f"{item.get('category')}::{item.get('ticker')}".lower()
        existing = deduped.get(key)
        if existing is None:
            deduped[key] = item
            continue
        existing_exact = bool(existing.get("crypto_id"))
        item_exact = bool(item.get("crypto_id"))
        if item_exact and not existing_exact:
            deduped[key] = item
    return list(deduped.values())


def _query_matching_assets(
    cursor,
    *,
    query: str,
    candidate: Optional[Dict[str, Any]],
    category: Optional[str],
    limit: int,
) -> List[Dict[str, Any]]:
    exact_symbols = [symbol.upper() for symbol in (candidate or {}).get("lookup_symbols", []) if symbol]
    exact_names = [(_normalize_text((candidate or {}).get("name")) or "").upper(), _normalize_text(query).upper()]
    exact_names = [value for value in exact_names if value]
    like_pattern = f"%{_normalize_text(query)}%"

    where_parts = [
        "("
        "UPPER(c.symbol_binance) = ANY(%s) "
        "OR UPPER(c.symbol_coingecko) = ANY(%s) "
        "OR UPPER(c.name) = ANY(%s) "
        "OR c.symbol_binance ILIKE %s "
        "OR c.symbol_coingecko ILIKE %s "
        "OR c.name ILIKE %s"
        ")"
    ]
    params: List[Any] = [exact_symbols, exact_symbols, exact_names, like_pattern, like_pattern, like_pattern]

    normalized_category = normalize_market_category(category)
    if normalized_category:
        where_parts.append("c.category = %s")
        params.append(normalized_category)

    params.extend([exact_symbols, exact_symbols, exact_names, limit])
    cursor.execute(
        f"""
        SELECT
            c.crypto_id,
            c.name,
            c.symbol_binance AS ticker,
            c.symbol_coingecko,
            c.category,
            c.is_active AS reference_is_active,
            c.created_at,
            c.last_updated_at
        FROM reference.cryptocurrencies c
        WHERE {" AND ".join(where_parts)}
        ORDER BY
            CASE
                WHEN UPPER(c.symbol_binance) = ANY(%s) OR UPPER(c.symbol_coingecko) = ANY(%s) THEN 0
                WHEN UPPER(c.name) = ANY(%s) THEN 1
                ELSE 2
            END,
            c.is_active DESC,
            CASE WHEN c.rank IS NULL THEN 1 ELSE 0 END,
            c.rank ASC NULLS LAST,
            c.name ASC
        LIMIT %s
        """,
        tuple(params),
    )
    return [dict(row) for row in cursor.fetchall()]


def get_user_preference_assets(access_token: str) -> Dict[str, Any]:
    try:
        user_id = get_user_id_from_token(access_token)
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SET TIME ZONE 'UTC';")
            cursor.execute(
                """
                SELECT
                    c.crypto_id,
                    c.name,
                    c.symbol_binance AS ticker,
                    c.category,
                    c.is_active AS reference_is_active,
                    ucp.created_at AS selected_at,
                    ucp.last_updated_at
                FROM auth.user_coin_preferences ucp
                JOIN reference.cryptocurrencies c ON ucp.crypto_id = c.crypto_id
                WHERE ucp.user_id = %s
                  AND ucp.is_active = TRUE
                ORDER BY COALESCE(ucp.last_updated_at, ucp.created_at) DESC, c.name ASC
                """,
                (user_id,),
            )
            assets = [_serialize_watchlist_asset(dict(row)) for row in cursor.fetchall()]
        return {"success": True, "count": len(assets), "assets": assets}
    except Exception as e:
        return {"success": False, "message": str(e), "assets": []}


def search_watchlist_assets(query: str, limit: int = 20, category: Optional[str] = None) -> Dict[str, Any]:
    normalized_query = _normalize_text(query)
    if not normalized_query:
        return {"success": True, "count": 0, "assets": []}

    try:
        candidate = _build_watchlist_candidate(normalized_query, category=category)
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SET TIME ZONE 'UTC';")
            db_rows = _query_matching_assets(
                cursor,
                query=normalized_query,
                candidate=candidate,
                category=category,
                limit=max(limit, 5),
            )
            assets = [_serialize_watchlist_asset(dict(row)) for row in db_rows]

        if candidate:
            heuristic_asset = {
                "crypto_id": None,
                "name": candidate["name"],
                "ticker": candidate["ticker"],
                "category": candidate["category"],
                "selected_at": None,
                "last_updated_at": None,
                "reference_is_active": True,
            }
            assets.append(heuristic_asset)

        assets = _dedupe_assets(assets)[:limit]
        return {"success": True, "count": len(assets), "assets": assets}
    except Exception as e:
        return {"success": False, "message": str(e), "assets": []}


def _resolve_asset_row(cursor, candidate: Dict[str, Any], create_if_missing: bool) -> Optional[Dict[str, Any]]:
    lookup_symbols = [symbol.upper() for symbol in candidate.get("lookup_symbols", []) if symbol]
    cursor.execute(
        """
        SELECT
            crypto_id,
            name,
            symbol_binance AS ticker,
            symbol_coingecko,
            category,
            is_active AS reference_is_active,
            created_at,
            last_updated_at
        FROM reference.cryptocurrencies
        WHERE UPPER(symbol_binance) = ANY(%s)
           OR UPPER(symbol_coingecko) = ANY(%s)
        ORDER BY is_active DESC, created_at ASC
        LIMIT 1
        """,
        (lookup_symbols, lookup_symbols),
    )
    row = cursor.fetchone()
    if row:
        return dict(row)
    if not create_if_missing:
        return None

    cursor.execute(
        """
        INSERT INTO reference.cryptocurrencies (
            symbol_binance,
            symbol_coingecko,
            name,
            category,
            is_active,
            created_at,
            last_updated_at
        )
        VALUES (%s, %s, %s, %s, TRUE, NOW(), NOW())
        RETURNING
            crypto_id,
            name,
            symbol_binance AS ticker,
            symbol_coingecko,
            category,
            is_active AS reference_is_active,
            created_at,
            last_updated_at
        """,
        (
            candidate["ticker"],
            candidate["symbol"],
            candidate["name"],
            candidate["category"],
        ),
    )
    return dict(cursor.fetchone())


def add_watchlist_asset(
    access_token: str,
    *,
    ticker: str,
    category: Optional[str] = None,
    name: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        candidate = _build_watchlist_candidate(ticker, category=category, name=name)
        if not candidate:
            return {"success": False, "message": "Ticker is required"}

        user_id = get_user_id_from_token(access_token)
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SET TIME ZONE 'UTC';")
            asset_row = _resolve_asset_row(cursor, candidate, create_if_missing=True)
            if not asset_row:
                return {"success": False, "message": "Unable to resolve watchlist asset"}

            cursor.execute(
                """
                INSERT INTO auth.user_coin_preferences (user_id, crypto_id, is_active, created_at, last_updated_at)
                VALUES (%s, %s, TRUE, NOW(), NOW())
                ON CONFLICT (user_id, crypto_id)
                DO UPDATE SET is_active = TRUE, last_updated_at = NOW()
                """,
                (user_id, asset_row["crypto_id"]),
            )
        asset_row["selected_at"] = asset_row.get("created_at")
        return {
            "success": True,
            "message": "Watchlist asset saved.",
            "asset": _serialize_watchlist_asset(asset_row),
        }
    except Exception as e:
        return {"success": False, "message": str(e)}


def remove_watchlist_asset(
    access_token: str,
    *,
    ticker: str,
    category: Optional[str] = None,
    name: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        candidate = _build_watchlist_candidate(ticker, category=category, name=name)
        if not candidate:
            return {"success": False, "message": "Ticker is required"}

        user_id = get_user_id_from_token(access_token)
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SET TIME ZONE 'UTC';")
            asset_row = _resolve_asset_row(cursor, candidate, create_if_missing=False)
            if not asset_row:
                return {"success": False, "message": "Watchlist asset not found"}

            cursor.execute(
                """
                UPDATE auth.user_coin_preferences
                SET is_active = FALSE, last_updated_at = NOW()
                WHERE user_id = %s AND crypto_id = %s
                """,
                (user_id, asset_row["crypto_id"]),
            )
        return {
            "success": True,
            "message": "Watchlist asset removed.",
            "asset": _serialize_watchlist_asset(asset_row),
        }
    except Exception as e:
        return {"success": False, "message": str(e)}
