"""Billing and credit service.

This module owns subscription checks, free monthly entitlements, paid credits,
and usage records. Route handlers should call this service instead of changing
credit tables directly.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from psycopg2.extras import Json

from db.connection import get_connection

MODULE_TECHNICAL = "technical"
MODULE_BALANCE_SHEET = "balance_sheet"
MODULE_COMMENTARY = "commentary"

FREE_LIMITS = {
    MODULE_TECHNICAL: 3,
    MODULE_BALANCE_SHEET: 3,
    # MODULE_COMMENTARY intentionally excluded — always credit-based
}

CREDIT_COSTS = {
    (MODULE_TECHNICAL, "basic"): 1,
    (MODULE_TECHNICAL, "advanced"): 2,
    (MODULE_TECHNICAL, "deep"): 3,
    (MODULE_BALANCE_SHEET, "basic"): 1,
    (MODULE_BALANCE_SHEET, "advanced"): 2,
    (MODULE_BALANCE_SHEET, "deep"): 3,
    (MODULE_COMMENTARY, "deep"): 3,
}


class BillingError(Exception):
    status_code = 400

    def __init__(self, message: str, code: str = "billing_error"):
        super().__init__(message)
        self.code = code


class SubscriptionRequired(BillingError):
    status_code = 403

    def __init__(self):
        super().__init__("Active Safeguard Pro subscription is required.", "subscription_required")


class InsufficientCredits(BillingError):
    status_code = 402

    def __init__(self, required: int, balance: int):
        super().__init__("Insufficient credits.", "insufficient_credits")
        self.required = required
        self.balance = balance


@dataclass(frozen=True)
class BillingReservation:
    user_id: int
    module: str
    analysis_level: str
    ticker: str
    request_key: str
    credits_charged: int
    used_free_allowance: bool
    entitlement_month: str
    transaction_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def current_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def estimate_credit_cost(module: str, analysis_level: str = "basic") -> int:
    return CREDIT_COSTS.get((module, analysis_level), 1)


def _free_columns(module: str) -> tuple[str, str, int]:
    if module == MODULE_TECHNICAL:
        return "technical_free_limit", "technical_free_used", FREE_LIMITS[MODULE_TECHNICAL]
    if module == MODULE_BALANCE_SHEET:
        return (
            "balance_sheet_free_limit",
            "balance_sheet_free_used",
            FREE_LIMITS[MODULE_BALANCE_SHEET],
        )
    raise BillingError(f"Unsupported billable module: {module}", "unsupported_module")


def ensure_active_pro(user_id: int, cur=None) -> None:
    own_conn = cur is None
    conn = None
    cursor = cur
    if own_conn:
        conn = get_connection()
        cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT 1
            FROM subscriptions
            WHERE user_id = %s
              AND plan = 'pro'
              AND status = 'active'
            LIMIT 1
            """,
            (user_id,),
        )
        if cursor.fetchone() is None:
            raise SubscriptionRequired()
    finally:
        if own_conn:
            cursor.close()
            conn.close()


def ensure_monthly_entitlement(user_id: int, month: str, cur) -> None:
    cur.execute(
        """
        INSERT INTO monthly_entitlements (
            user_id, entitlement_month,
            technical_free_limit, balance_sheet_free_limit
        )
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (user_id, entitlement_month) DO NOTHING
        """,
        (user_id, month, FREE_LIMITS[MODULE_TECHNICAL], FREE_LIMITS[MODULE_BALANCE_SHEET]),
    )


def get_billing_status(user_id: int) -> dict[str, Any]:
    month = current_month()
    conn = get_connection()
    cur = conn.cursor()
    try:
        ensure_monthly_entitlement(user_id, month, cur)
        cur.execute(
            """
            SELECT plan, status
            FROM subscriptions
            WHERE user_id = %s
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        sub = cur.fetchone()
        cur.execute(
            """
            SELECT balance
            FROM credit_wallets
            WHERE user_id = %s
            """,
            (user_id,),
        )
        wallet = cur.fetchone()
        cur.execute(
            """
            SELECT technical_free_limit, technical_free_used,
                   balance_sheet_free_limit, balance_sheet_free_used
            FROM monthly_entitlements
            WHERE user_id = %s AND entitlement_month = %s
            """,
            (user_id, month),
        )
        ent = cur.fetchone()
        conn.commit()
        technical_limit, technical_used, balance_limit, balance_used = ent
        is_pro = bool(sub and sub[0] == "pro" and sub[1] == "active")
        if not is_pro:
            technical_limit = 0
            technical_used = 0
            balance_limit = 0
            balance_used = 0
        return {
            "plan": sub[0] if sub else None,
            "subscription_status": sub[1] if sub else "inactive",
            "is_pro": is_pro,
            "credits": int(wallet[0]) if wallet else 0,
            "month": month,
            "free_usage": {
                MODULE_TECHNICAL: {
                    "limit": int(technical_limit),
                    "used": int(technical_used),
                    "remaining": max(0, int(technical_limit) - int(technical_used)),
                },
                MODULE_BALANCE_SHEET: {
                    "limit": int(balance_limit),
                    "used": int(balance_used),
                    "remaining": max(0, int(balance_limit) - int(balance_used)),
                },
            },
            "demo_mode": True,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def set_demo_plan(user_id: int, plan: str) -> None:
    """Persist a demo plan for local upgrade/downgrade flows.

    Production billing should update subscriptions from Stripe webhooks instead
    of calling this helper.
    """
    normalized = (plan or "").strip().lower()
    if normalized not in ("free", "pro"):
        raise BillingError("plan must be either free or pro", "invalid_plan")

    status = "active" if normalized == "pro" else "inactive"
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO subscriptions (user_id, plan, status, provider)
            VALUES (%s, %s, %s, 'demo')
            ON CONFLICT (user_id, provider) DO UPDATE
            SET plan = EXCLUDED.plan,
                status = EXCLUDED.status,
                updated_at = NOW()
            """,
            (user_id, normalized, status),
        )
        cur.execute(
            """
            INSERT INTO credit_wallets (user_id, balance)
            VALUES (%s, 0)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id,),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def reserve_analysis(
    user_id: int,
    module: str,
    ticker: str,
    analysis_level: str = "basic",
    request_key: str | None = None,
) -> BillingReservation:
    """Reserve one live analysis run.

    Cache hits should not call this function. A failed live job must call
    refund_reservation.
    """
    month = current_month()
    request_key = request_key or f"{user_id}:{module}:{analysis_level}:{ticker}:{datetime.now(timezone.utc).isoformat()}"
    cost = estimate_credit_cost(module, analysis_level)

    conn = get_connection()
    cur = conn.cursor()
    try:
        ensure_active_pro(user_id, cur)
        ensure_monthly_entitlement(user_id, month, cur)

        # Only check free allowance for modules that have a free quota
        if module in FREE_LIMITS:
            limit_col, used_col, _ = _free_columns(module)
            cur.execute(
                f"""
                SELECT {limit_col}, {used_col}
                FROM monthly_entitlements
                WHERE user_id = %s AND entitlement_month = %s
                FOR UPDATE
                """,
                (user_id, month),
            )
            free_limit, free_used = cur.fetchone()
            if int(free_used) < int(free_limit):
                cur.execute(
                    f"""
                    UPDATE monthly_entitlements
                    SET {used_col} = {used_col} + 1, updated_at = NOW()
                    WHERE user_id = %s AND entitlement_month = %s
                    """,
                    (user_id, month),
                )
                cur.execute(
                    """
                    INSERT INTO credit_transactions (
                        user_id, module, credits_delta, reason, request_key, metadata
                    )
                    VALUES (%s, %s, 0, 'free_usage_reserved', %s, %s)
                    RETURNING id
                    """,
                    (
                        user_id,
                        module,
                        request_key,
                        Json({"ticker": ticker, "analysis_level": analysis_level, "month": month}),
                    ),
                )
                transaction_id = cur.fetchone()[0]
                conn.commit()
                return BillingReservation(
                    user_id=user_id,
                    module=module,
                    analysis_level=analysis_level,
                    ticker=ticker,
                    request_key=request_key,
                    credits_charged=0,
                    used_free_allowance=True,
                    entitlement_month=month,
                    transaction_id=int(transaction_id),
                )

        cur.execute(
            """
            SELECT balance
            FROM credit_wallets
            WHERE user_id = %s
            FOR UPDATE
            """,
            (user_id,),
        )
        wallet = cur.fetchone()
        balance = int(wallet[0]) if wallet else 0
        if balance < cost:
            raise InsufficientCredits(required=cost, balance=balance)

        cur.execute(
            """
            UPDATE credit_wallets
            SET balance = balance - %s, updated_at = NOW()
            WHERE user_id = %s
            """,
            (cost, user_id),
        )
        cur.execute(
            """
            INSERT INTO credit_transactions (
                user_id, module, credits_delta, reason, request_key, metadata
            )
            VALUES (%s, %s, %s, 'paid_credit_reserved', %s, %s)
            RETURNING id
            """,
            (
                user_id,
                module,
                -cost,
                request_key,
                Json({"ticker": ticker, "analysis_level": analysis_level}),
            ),
        )
        transaction_id = cur.fetchone()[0]
        conn.commit()
        return BillingReservation(
            user_id=user_id,
            module=module,
            analysis_level=analysis_level,
            ticker=ticker,
            request_key=request_key,
            credits_charged=cost,
            used_free_allowance=False,
            entitlement_month=month,
            transaction_id=int(transaction_id),
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def refund_reservation(reservation: dict[str, Any] | BillingReservation, reason: str = "job_failed") -> None:
    if isinstance(reservation, BillingReservation):
        data = reservation.to_dict()
    else:
        data = dict(reservation)

    conn = get_connection()
    cur = conn.cursor()
    try:
        if data.get("used_free_allowance"):
            _, used_col, _ = _free_columns(data["module"])
            cur.execute(
                f"""
                UPDATE monthly_entitlements
                SET {used_col} = GREATEST(0, {used_col} - 1), updated_at = NOW()
                WHERE user_id = %s AND entitlement_month = %s
                """,
                (data["user_id"], data["entitlement_month"]),
            )
            delta = 0
        else:
            delta = int(data.get("credits_charged") or 0)
            if delta > 0:
                cur.execute(
                    """
                    UPDATE credit_wallets
                    SET balance = balance + %s, updated_at = NOW()
                    WHERE user_id = %s
                    """,
                    (delta, data["user_id"]),
                )

        cur.execute(
            """
            INSERT INTO credit_transactions (
                user_id, module, credits_delta, reason, request_key, metadata
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (request_key) DO NOTHING
            """,
            (
                data["user_id"],
                data["module"],
                delta,
                reason,
                f"{data['request_key']}:refund",
                Json({"original_request_key": data["request_key"]}),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def record_usage(
    user_id: int,
    module: str,
    ticker: str,
    source: str,
    analysis_level: str = "basic",
    credits_charged: int = 0,
    used_free_allowance: bool = False,
    request_key: str | None = None,
    job_id: str | None = None,
    status: str = "completed",
    metadata: dict[str, Any] | None = None,
) -> None:
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO analysis_usage (
                user_id, module, analysis_level, ticker, source,
                credits_charged, used_free_allowance, request_key, job_id,
                status, metadata
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (request_key) DO NOTHING
            """,
            (
                user_id,
                module,
                analysis_level,
                ticker,
                source,
                credits_charged,
                used_free_allowance,
                request_key,
                job_id,
                status,
                Json(metadata or {}),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
