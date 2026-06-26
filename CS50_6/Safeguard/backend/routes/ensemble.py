"""Routes for ensemble model performance metrics."""
import json
from pathlib import Path

from flask import Blueprint, jsonify, request

ensemble_bp = Blueprint("ensemble", __name__)

_MODELS_DIR = Path(__file__).parent.parent.parent / "models" / "ensemble"


def _load_performance(interval: str) -> dict | None:
    path = _MODELS_DIR / interval / "performance.json"
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


@ensemble_bp.route("/ensemble/performance")
def get_performance():
    """
    GET /api/ensemble/performance?interval=1h

    Returns model performance metrics saved at training time:
      holdout_f1, sharpe, win_rate, avg_return_trade, bh_avg_return,
      n_trades, factor_ic, factor_icir, factor_significant
    """
    interval = request.args.get("interval", "1d")
    if interval not in ("1h", "1d", "1wk"):
        return jsonify({"error": "interval must be 1h, 1d, or 1wk"}), 400

    data = _load_performance(interval)
    if data is None:
        return jsonify({
            "error": "not_trained",
            "message": f"No performance data for interval={interval}. Run train.py first.",
        }), 404

    return jsonify(data)


@ensemble_bp.route("/ensemble/performance/all")
def get_all_performance():
    """
    GET /api/ensemble/performance/all

    Returns performance for all three intervals in one call.
    Missing intervals are returned as null.
    """
    result = {}
    for iv in ("1h", "1d", "1wk"):
        result[iv] = _load_performance(iv)
    return jsonify(result)
