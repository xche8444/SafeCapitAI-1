"""Billing status and demo credit endpoints."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from billing.auth import resolve_current_user
from billing.service import BillingError, get_billing_status, set_demo_plan
from db.connection import get_connection

billing_bp = Blueprint("billing", __name__, url_prefix="/billing")


@billing_bp.route("/status")
def billing_status():
    user = resolve_current_user(request)
    status = get_billing_status(user.id)
    return jsonify({"user": {"id": user.id, "email": user.email}, **status})


@billing_bp.route("/demo/add-credits", methods=["POST"])
def add_demo_credits():
    """Add credits for local/demo testing until Stripe is connected."""
    user = resolve_current_user(request)
    body = request.get_json(silent=True) or {}
    amount = int(body.get("amount", 10))
    if amount < 1 or amount > 500:
        return jsonify({"error": "amount must be between 1 and 500"}), 400

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO credit_wallets (user_id, balance)
            VALUES (%s, %s)
            ON CONFLICT (user_id) DO UPDATE
            SET balance = credit_wallets.balance + EXCLUDED.balance,
                updated_at = NOW()
            """,
            (user.id, amount),
        )
        cur.execute(
            """
            INSERT INTO credit_transactions (user_id, module, credits_delta, reason, metadata)
            VALUES (%s, 'demo', %s, 'demo_credit_grant', %s::jsonb)
            """,
            (user.id, amount, '{"source":"demo_endpoint"}'),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return jsonify({"ok": True, "amount": amount, "billing": get_billing_status(user.id)})


@billing_bp.route("/demo/set-plan", methods=["POST"])
def set_plan_demo():
    """Switch between Free and Pro for local/demo testing.

    In production this should be replaced by auth + Stripe webhook state.
    """
    user = resolve_current_user(request)
    body = request.get_json(silent=True) or {}
    plan = body.get("plan", "free")
    try:
        set_demo_plan(user.id, plan)
    except BillingError as e:
        return jsonify({"error": str(e), "code": e.code}), e.status_code

    return jsonify({"ok": True, "billing": get_billing_status(user.id)})
