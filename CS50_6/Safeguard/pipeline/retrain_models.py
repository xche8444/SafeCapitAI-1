"""
pipeline/retrain_models.py — Full Model Retraining Script, run after improvements 1-5

How to run, under the CS50_6/Safeguard/ directory:
    python -m pipeline.retrain_models

Or train a specific family separately:
    python -m pipeline.retrain_models --family chart
    python -m pipeline.retrain_models --family candlestick
    python -m pipeline.retrain_models --family context
"""
import argparse
import os
import sys
import glob

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
sys.path.insert(0, _ROOT)

from pipeline.boost import (
    MODELS_DIR,
    GROUP_A_PATTERNS_CHART,
    GROUP_A_PATTERNS_CANDLESTICK,
    train_per_pattern,
    train_general,
)
from pipeline.context_predictor import train_context_model


# ── Old models to be deleted (grouped by family, only deleted when the corresponding --family is specified) ──────────────
_STALE_CHART = [
    os.path.join(MODELS_DIR, "1h", "boost_chart_*.pkl"),
    os.path.join(MODELS_DIR, "1h", "boost_chart_*_enc.pkl"),
]
_STALE_CANDLESTICK = [
    os.path.join(MODELS_DIR, "1h", "boost_candlestick_*.pkl"),
    os.path.join(MODELS_DIR, "1h", "boost_candlestick_*_enc.pkl"),
]
_STALE_CONTEXT = [
    os.path.join(MODELS_DIR, "context_predictor.pkl"),      # legacy single-file (if present)
    os.path.join(MODELS_DIR, "context_predictor_1h.pkl"),
    os.path.join(MODELS_DIR, "context_predictor_1d.pkl"),
    os.path.join(MODELS_DIR, "context_predictor_1wk.pkl"),
]

STALE_PATTERNS = _STALE_CHART + _STALE_CANDLESTICK + _STALE_CONTEXT


def _delete_stale(patterns: list[str]) -> None:
    print("\n[retrain] Deleting old model files...")
    deleted = 0
    for pat in patterns:
        for path in glob.glob(pat):
            os.remove(path)
            print(f"  deleted: {path}")
            deleted += 1
    if deleted == 0:
        print("  (No old files found, skipping)")
    else:
        print(f"  Total deleted: {deleted} files")


def train_chart(interval: str = "1h") -> None:
    print(f"\n{'='*60}")
    print(f"  Training chart per-pattern models [{interval}]")
    print(f"{'='*60}")
    for pname in GROUP_A_PATTERNS_CHART:
        result = train_per_pattern(pname, family="chart", interval=interval)
        status = result.get("status")
        if status == "trained":
            print(f"  [OK] {pname} — F1={result['f1']:.4f}  n={result['n_samples']}")
        else:
            print(f"  [SKIP] {pname} — {status}")

    print(f"\n{'='*60}")
    print(f"  Training chart general model [{interval}]")
    print(f"{'='*60}")
    result = train_general(family="chart", interval=interval)
    print(f"  chart general: {result}")


def train_candlestick(interval: str = "1h") -> None:
    print(f"\n{'='*60}")
    print(f"  Training candlestick per-pattern models [{interval}]")
    print(f"{'='*60}")
    for pname in GROUP_A_PATTERNS_CANDLESTICK:
        result = train_per_pattern(pname, family="candlestick", interval=interval)
        status = result.get("status")
        if status == "trained":
            print(f"  [OK] {pname} — F1={result['f1']:.4f}  n={result['n_samples']}")
        else:
            print(f"  [SKIP] {pname} — {status}")

    print(f"\n{'='*60}")
    print(f"  Training candlestick general model [{interval}]")
    print(f"{'='*60}")
    result = train_general(family="candlestick", interval=interval)
    print(f"  candlestick general: {result}")


def train_context(intervals: "list[str] | None" = None) -> None:
    """
    Training context predictors for all intervals.
    intervals : Defaults to ["1h", "1d", "1wk"]; can specify a subset, e.g., ["1h"].
    """
    if intervals is None:
        intervals = ["1h", "1d", "1wk"]
    for iv in intervals:
        print(f"\n{'='*60}")
        print(f"  Training context predictor [{iv}]（57D, HistGBM+balanced）")
        print(f"{'='*60}")
        result = train_context_model(interval=iv)
        status = result.get("status")
        if status == "trained":
            print(f"  [OK] {iv} — F1={result['cv_f1']:.4f}  n={result['n_samples']}")
        else:
            print(f"  [SKIP] {iv} — {status} (n={result.get('n_samples', 0)})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrain ML boost models after v3 changes.")
    parser.add_argument(
        "--family", type=str, default="all",
        choices=["all", "chart", "candlestick", "context"],
        help="Only train a specific family (default: all)",
    )
    parser.add_argument(
        "--interval", type=str, default="1h",
        choices=["1h", "1d", "1wk"],
        help="K-line interval (default: 1h, currently only 1h has sufficient data)",
    )
    parser.add_argument(
        "--skip-delete", action="store_true",
        help="Skip deleting old files (for testing purposes, not recommended for normal use)",
    )
    args = parser.parse_args()

    if not args.skip_delete:
        if args.family == "all":
            _delete_stale(STALE_PATTERNS)
        elif args.family == "chart":
            _delete_stale(_STALE_CHART)
        elif args.family == "candlestick":
            _delete_stale(_STALE_CANDLESTICK)
        elif args.family == "context":
            _delete_stale(_STALE_CONTEXT)

    if args.family in ("all", "chart"):
        train_chart(args.interval)

    if args.family in ("all", "candlestick"):
        train_candlestick(args.interval)

    if args.family in ("all", "context"):
        train_context()

    print(f"\n[retrain] All done. Models saved to: {MODELS_DIR}/")


if __name__ == "__main__":
    main()
