"""
routes/commentary.py — Layer 3 comprehensive commentary endpoint

GET /commentary?ticker=AAPL&lang=zh[&force=true]
Response (Normal):
  {
    "ticker":     "AAPL",
    "verdict":    "Positive | Neutral | Negative",
    "confidence": 0.82,
    "analysis":   "...",
    "source":     "groq | ollama | cache | fallback"
  }
Response (Insufficient balance, HTTP 200):
  {
    "ticker":  "AAPL",
    "error":   "insufficient_credits",
    "required": 3,
    "balance":  1
  }
"""

import logging
from flask import Blueprint, request, jsonify

from billing.auth import resolve_current_user
from billing.service import (
    MODULE_COMMENTARY,
    InsufficientCredits,
    SubscriptionRequired,
    record_usage,
    refund_reservation,
    reserve_analysis,
)

commentary_bp = Blueprint("commentary", __name__)
logger = logging.getLogger(__name__)

# Singleton: initialized once per Flask process lifetime, reuses the connection
_generator = None


def _get_generator():
    global _generator
    if _generator is None:
        try:
            import sys, os
            safeguard_root = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..")
            )
            if safeguard_root not in sys.path:
                sys.path.insert(0, safeguard_root)
            from Layer3_model.generator import Layer3Generator
            _generator = Layer3Generator()
        except Exception as e:
            logger.error("Failed to initialize Layer3Generator: %s", e)
            _generator = None
    return _generator


@commentary_bp.route("/commentary")
def get_commentary():
    ticker = request.args.get("ticker", "AAPL").upper().strip()
    lang = request.args.get("lang", "zh").lower().strip()

    # Normalize: strip locale suffix (e.g. zh-CN → zh, pt-BR → pt)
    lang = lang.split("-")[0]
    if not lang or len(lang) > 5:
        lang = "en"

    force = request.args.get("force", "false").lower() == "true"
    user = resolve_current_user(request)

    # ── Billing gate (only for force=True / live Groq calls) ──────────────────
    reservation = None
    if force:
        try:
            reservation = reserve_analysis(
                user_id=user.id,
                module=MODULE_COMMENTARY,
                ticker=ticker,
                analysis_level="deep",
            )
        except InsufficientCredits as e:
            return jsonify({
                "ticker": ticker,
                "error": "insufficient_credits",
                "required": e.required,
                "balance": e.balance,
            }), 200
        except SubscriptionRequired:
            return jsonify({
                "ticker": ticker,
                "error": "subscription_required",
            }), 200

    # ── Generator ─────────────────────────────────────────────────────────────
    gen = _get_generator()
    if gen is None:
        if reservation:
            try:
                refund_reservation(reservation)
            except Exception:
                pass
        return jsonify({
            "ticker": ticker,
            "verdict": "Neutral",
            "confidence": 0.0,
            "analysis": "Commentary service is temporarily unavailable.",
            "source": "error",
        }), 503

    try:
        result = gen.generate(ticker, lang=lang, force=force)

        if reservation:
            record_usage(
                user_id=user.id,
                module=MODULE_COMMENTARY,
                ticker=ticker,
                source=result.get("source", "groq"),
                analysis_level="deep",
                credits_charged=reservation.credits_charged,
                used_free_allowance=reservation.used_free_allowance,
                request_key=reservation.request_key,
                status="completed",
            )

        return jsonify({"ticker": ticker, **result})

    except Exception as e:
        if reservation:
            try:
                refund_reservation(reservation)
            except Exception:
                pass
        logger.exception("Commentary generation error for %s: %s", ticker, e)
        return jsonify({
            "ticker": ticker,
            "verdict": "Neutral",
            "confidence": 0.0,
            "analysis": "An internal error occurred.",
            "source": "error",
        }), 500
