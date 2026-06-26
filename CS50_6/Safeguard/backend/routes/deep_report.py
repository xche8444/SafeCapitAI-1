"""Streaming deep report routes."""

from __future__ import annotations

import json
import logging

from flask import Blueprint, Response, request, stream_with_context

from billing.auth import resolve_current_user
from billing.service import (
    MODULE_COMMENTARY,
    BillingError,
    InsufficientCredits,
    SubscriptionRequired,
    record_usage,
    refund_reservation,
    reserve_analysis,
)

deep_report_bp = Blueprint("deep_report", __name__)
logger = logging.getLogger(__name__)

_adapter = None


def _get_adapter():
    global _adapter
    if _adapter is None:
        import os
        import sys

        safeguard_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        if safeguard_root not in sys.path:
            sys.path.insert(0, safeguard_root)
        from Layer3_model.tradingagents_adapter import ResearchDebateAdapter

        _adapter = ResearchDebateAdapter()
    return _adapter


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=True, default=str)}\n\n"


def _normalize_symbol(raw_symbol: str | None) -> str:
    return (raw_symbol or "AAPL").strip().upper()


@deep_report_bp.route("/deep-report/stream", methods=["POST"])
def stream_deep_report():
    body = request.get_json(silent=True) or {}
    ticker = _normalize_symbol(body.get("ticker"))
    lang = (body.get("lang") or "en").split("-")[0].lower()
    user = resolve_current_user(request)
    request_key = body.get("request_key")

    try:
        reservation = reserve_analysis(
            user_id=user.id,
            module=MODULE_COMMENTARY,
            ticker=ticker,
            analysis_level="deep",
            request_key=request_key,
        )
    except InsufficientCredits as e:
        return Response(
            _sse(
                "error",
                {
                    "type": "error",
                    "error": "insufficient_credits",
                    "required": e.required,
                    "balance": e.balance,
                    "message": "Insufficient credits for this deep report.",
                },
            ),
            mimetype="text/event-stream",
        )
    except SubscriptionRequired:
        return Response(
            _sse(
                "error",
                {
                    "type": "error",
                    "error": "subscription_required",
                    "message": "Safeguard Pro subscription required.",
                },
            ),
            mimetype="text/event-stream",
        )
    except BillingError as e:
        return Response(
            _sse("error", {"type": "error", "error": e.code, "message": str(e)}),
            mimetype="text/event-stream",
        )

    @stream_with_context
    def generate():
        completed = False
        try:
            yield _sse(
                "status",
                {
                    "type": "status",
                    "stage": "started",
                    "message": f"Research debate started for {ticker}.",
                    "credits_charged": reservation.credits_charged,
                },
            )
            adapter = _get_adapter()
            for payload in adapter.stream_debate(ticker, lang=lang):
                event = payload.get("type", "message")
                yield _sse(event, payload)
                if event == "final":
                    completed = True

            if completed:
                record_usage(
                    user_id=user.id,
                    module=MODULE_COMMENTARY,
                    ticker=ticker,
                    source="research_debate",
                    analysis_level="deep",
                    credits_charged=reservation.credits_charged,
                    used_free_allowance=reservation.used_free_allowance,
                    request_key=reservation.request_key,
                    status="completed",
                    metadata={"endpoint": "/deep-report/stream"},
                )
                yield _sse("done", {"type": "done", "message": "Deep report completed."})
            else:
                refund_reservation(reservation)
                yield _sse(
                    "error",
                    {
                        "type": "error",
                        "error": "generation_failed",
                        "message": "Deep report could not be completed.",
                    },
                )
        except Exception as exc:
            logger.exception("Deep report stream failed for %s: %s", ticker, exc)
            try:
                refund_reservation(reservation)
            except Exception:
                logger.exception("Failed to refund deep report reservation for %s", ticker)
            yield _sse(
                "error",
                {
                    "type": "error",
                    "error": "internal_error",
                    "message": "Deep report generation failed.",
                },
            )

    return Response(generate(), mimetype="text/event-stream")
