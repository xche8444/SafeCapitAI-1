"""Routes for pattern detection and CRUD."""
import re


from flask import Blueprint, jsonify, request

from billing.auth import resolve_current_user
from billing.service import (
    BillingError,
    MODULE_TECHNICAL,
    ensure_active_pro,
    record_usage,
    reserve_analysis,
)
from service import (
    get_all_patterns, delete_pattern, update_pattern,
    get_recent_boosted_patterns, get_cached_detection_result, get_patterns_summary,
    get_detection_interval_status,
)
from detection_tasks import (
    enqueue_detection_job, get_job_status, QueueUnavailableError,
    find_active_detection_job,
)
patterns_bp = Blueprint("patterns", __name__)
_SYMBOL_PATTERN = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
# Only intervals natively supported by the upstream data source (Yahoo Finance).
# "30m" and "4h" were removed: Yahoo has no 4h interval and there is no
# resampling logic, so those requests always returned empty and blocked the
# multi-timeframe trend panel from ever becoming ready.
_VALID_INTERVALS = {"1h", "1d", "1wk"}


def _normalize_symbol(raw_symbol):
    symbol = (raw_symbol or "").strip().upper()
    if not symbol:
        return None, "symbol is required"
    if not _SYMBOL_PATTERN.match(symbol):
        return None, "invalid symbol format"
    return symbol, None


def _normalize_interval(raw_interval):
    interval = (raw_interval or "").strip().lower() or None
    if interval and interval not in _VALID_INTERVALS:
        return None, f"interval must be one of {sorted(_VALID_INTERVALS)}"
    return interval, None


@patterns_bp.route("/patterns")
def get_patterns():
    raw_symbol = request.args.get("ticker")
    symbol, symbol_error = _normalize_symbol(raw_symbol) if raw_symbol else (None, None)
    if symbol_error:
        return jsonify({"error": symbol_error}), 400

    raw_limit = request.args.get("limit", "200")
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"error": "limit must be an integer"}), 400
    if limit < 1 or limit > 1000:
        return jsonify({"error": "limit must be between 1 and 1000"}), 400

    interval, interval_error = _normalize_interval(request.args.get("interval"))
    if interval_error:
        return jsonify({"error": interval_error}), 400

    return jsonify(get_all_patterns(ticker=symbol, limit=limit, time_interval=interval))


@patterns_bp.route("/patterns/summary")
def get_patterns_summary_api():
    raw_symbol = request.args.get("ticker")
    symbol, symbol_error = _normalize_symbol(raw_symbol) if raw_symbol else (None, None)
    if symbol_error:
        return jsonify({"error": symbol_error}), 400

    interval, interval_error = _normalize_interval(request.args.get("interval"))
    if interval_error:
        return jsonify({"error": interval_error}), 400

    return jsonify(get_patterns_summary(ticker=symbol, time_interval=interval))


@patterns_bp.route("/pattern/<int:id>", methods=["DELETE"])
def delete_pattern_api(id):
    delete_pattern(id)
    return jsonify({"message": "deleted"})


@patterns_bp.route("/pattern/<int:id>", methods=["PUT"])
def update_pattern_api(id):
    data = request.json
    update_pattern(id, data.get("name"), data.get("time"), data.get("signal"))
    return jsonify({"message": "updated"})


@patterns_bp.route("/patterns/recent-boosted")
def get_recent_boosted():
    raw_symbol = request.args.get("ticker")
    symbol, symbol_error = _normalize_symbol(raw_symbol) if raw_symbol else (None, None)
    if symbol_error:
        return jsonify({"error": symbol_error}), 400

    raw_limit = request.args.get("limit", "5")
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"error": "limit must be an integer"}), 400
    if limit < 1 or limit > 50:
        return jsonify({"error": "limit must be between 1 and 50"}), 400

    interval, interval_error = _normalize_interval(request.args.get("interval"))
    if interval_error:
        return jsonify({"error": interval_error}), 400

    return jsonify(get_recent_boosted_patterns(ticker=symbol, limit=limit, time_interval=interval))


@patterns_bp.route("/detection/cached")
def get_cached_detection():
    """Return cached detection result from DB without running the pipeline."""
    raw_symbol = request.args.get("symbol") or request.args.get("ticker")
    symbol, symbol_error = _normalize_symbol(raw_symbol or "")
    if symbol_error:
        return jsonify({"error": symbol_error}), 400

    user = resolve_current_user(request)
    try:
        ensure_active_pro(user.id)
    except BillingError as e:
        return jsonify({"error": str(e), "code": e.code}), e.status_code

    lang = request.args.get("lang", "en")
    result = get_cached_detection_result(symbol)
    if result is None:
        return jsonify({"error": "no cached data", "symbol": symbol}), 404

    if lang not in ("en", "en-US", "") and "interpretation" in result:
        try:
            from deep_translator import GoogleTranslator
            target = "zh-CN" if "zh" in lang.lower() else lang
            translator = GoogleTranslator(source='auto', target=target)
            result["interpretation"] = translator.translate(result["interpretation"])
        except Exception as e:
            print("Detection translation error:", e)

    record_usage(
        user_id=user.id,
        module=MODULE_TECHNICAL,
        ticker=symbol,
        source="cache",
        analysis_level="basic",
        credits_charged=0,
        used_free_allowance=False,
        status="completed",
        metadata={"cache_hit": True, "endpoint": "/detection/cached"},
    )

    return jsonify(result)

_REQUIRED_TREND_INTERVALS = ("1h", "1d", "1wk")


@patterns_bp.route("/detection/multitimeframe/ensure", methods=["POST"])
def ensure_multitimeframe_detection():
    body = request.get_json(silent=True) or {}
    requested_symbol = body.get("symbol") or request.args.get("symbol")
    symbol, symbol_error = _normalize_symbol(requested_symbol or "")
    if symbol_error:
        return jsonify({"error": symbol_error}), 400

    user = resolve_current_user(request)
    try:
        ensure_active_pro(user.id)
    except BillingError as e:
        return jsonify({"error": str(e), "code": e.code}), e.status_code

    interval_status = get_detection_interval_status(symbol, list(_REQUIRED_TREND_INTERVALS))
    jobs = {}

    for interval in _REQUIRED_TREND_INTERVALS:
        if interval_status.get(interval):
            continue

        active_job_id = find_active_detection_job(symbol, interval)
        if active_job_id:
            jobs[interval] = active_job_id
            continue

        jobs[interval] = enqueue_detection_job(
            symbol,
            billing_reservation=None,
            interval=interval,
        )

    cached = get_cached_detection_result(symbol)

    return jsonify({
        "symbol": symbol,
        "status": "ready" if not jobs else "refreshing",
        "interval_status": interval_status,
        "jobs": jobs,
        "cached": cached,
    })

@patterns_bp.route("/run-detection", methods=["POST"])
def run_detection():
    """Enqueue detection as a background job; poll status via /run-detection/status/<job_id>."""
    body = request.get_json(silent=True) or {}
    requested_symbol = (
        body.get("symbol")
        or body.get("ticker")
        or request.args.get("symbol")
        or request.args.get("ticker")
        or "USO"
        )
    symbol, symbol_error = _normalize_symbol(requested_symbol)
    if symbol_error:
        return jsonify({"error": symbol_error}), 400
    interval, interval_error = _normalize_interval(body.get("interval") or request.args.get("interval"))
    if interval_error:
        return jsonify({"error": interval_error}), 400
    interval = interval or "1h"

    user = resolve_current_user(request)
    analysis_level = (body.get("analysis_level") or request.args.get("analysis_level") or "basic").strip().lower()
    request_key = body.get("request_key") or request.args.get("request_key")
    force_live = bool(body.get("force_live") or request.args.get("force_live") in ("1", "true", "yes"))

    cached = None if force_live or interval != "1h" else get_cached_detection_result(symbol)
    if cached is not None:
        record_usage(
            user_id=user.id,
            module=MODULE_TECHNICAL,
            ticker=symbol,
            source="cache",
            analysis_level=analysis_level,
            credits_charged=0,
            used_free_allowance=False,
            request_key=request_key,
            status="completed",
            metadata={"cache_hit": True},
        )
        return jsonify({
            "status": "done",
            "source": "cache",
            "credit_used": 0,
            "used_free_allowance": False,
            "force_live": False,
            "result": cached,
        })

    try:
        reservation = reserve_analysis(
            user_id=user.id,
            module=MODULE_TECHNICAL,
            ticker=symbol,
            analysis_level=analysis_level,
            request_key=request_key,
        )
    except BillingError as e:
        payload = {"error": str(e), "code": e.code}
        if hasattr(e, "required"):
            payload["required"] = e.required
            payload["balance"] = e.balance
        return jsonify(payload), e.status_code

    try:
        job_id = enqueue_detection_job(symbol, billing_reservation=reservation.to_dict(), interval=interval)
    except QueueUnavailableError as e:
        return jsonify({"error": "queue_unavailable", "message": str(e)}), 503

    return jsonify({
        "job_id": job_id,
        "interval": interval,
        "status": "accepted",
        "source": "live",
        "force_live": force_live,
        "credit_used": reservation.credits_charged,
        "used_free_allowance": reservation.used_free_allowance,
        "message": f"Detection started for {symbol}. Poll /run-detection/status/{job_id}",
    }), 202


@patterns_bp.route("/run-detection/status/<job_id>")
def run_detection_status(job_id):
    job = get_job_status(job_id)
    if job is None:
        return jsonify({"error": "job not found"}), 404

    lang = request.args.get("lang", "en")
    if job.get("status") == "done" and "result" in job and "interpretation" in job["result"]:
        if lang not in ("en", "en-US", ""):
            try:
                from deep_translator import GoogleTranslator
                target = "zh-CN" if "zh" in lang.lower() else lang
                translator = GoogleTranslator(source='auto', target=target)
                job["result"]["interpretation"] = translator.translate(job["result"]["interpretation"])
            except Exception as e:
                print("Detection translation error:", e)

    return jsonify(job)
