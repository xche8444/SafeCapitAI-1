"""
pipeline/boost_runner.py — ML Boost Layer Entry Point
================================================================
Responsibilities:
  1. CLI offline interface
       python -m pipeline.boost_runner --mode diagnose
       python -m pipeline.boost_runner --mode train-all
       python -m pipeline.boost_runner --mode compare
       python -m pipeline.boost_runner --mode status

  2. boost_all(): Online interface, called by detection_tasks.py / scheduler.py
       Routing logic (chart / candlestick):
         Dedicated model exists (Group A) → boost_{family}_{slug}.pkl
         No dedicated model (Group B) → boost_{family}_general.pkl
         Neither exists / candlestick Group C → return unchanged, without affecting the existing pipeline
       [v2] Combination method: multiplicative gating (replaces the previous additive 0.6/0.4 mixture)
            final_score = base_score × multiplier(model_confidence)
            multiplier ∈ [1-sensitivity, 1+sensitivity], neutral interval = 1.0

  3. Multi-interval support (--interval 1h/1d/1wk):
       Training/inference is routed to the models/{interval}/ subdirectory

  4. model_key_exists(): Check whether the model file exists
================================================================
"""
from __future__ import annotations

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from pipeline.boost import (
    predict, compare, diagnose_per_pattern,
    train_per_pattern, train_general,
    model_key_exists, get_model_f1, _to_slug,
    GROUP_A_PATTERNS_CHART, GROUP_A_PATTERNS_CANDLESTICK,
    GROUP_A_PATTERNS, MODELS_DIR, get_models_dir,
    _CHART_REVERSAL_NAMES, _CHART_CONTINUATION_NAMES,
)
from pipeline.context_predictor import (
    CONTEXT_HORIZON_GRID,
    predict_context, train_context_model,  # noqa: F401
)

# Fall back to the general model when the per-pattern model F1 is lower than this threshold
_PER_MODEL_F1_THRESHOLD = 0.50

# [v2] Add candlestick; keep the original chart family
SUPPORTED_FAMILIES = ["chart", "candlestick"]

# [v2] candlestick Group C does not use ML, consistent with boost_model
_CANDLESTICK_GROUP_C = {"Doji", "Spinning Top", "Harami"}


# ════════════════════════════════════════════════════════════════
#  [v2] Multiplicative gating helper functions, replacing the original _W_BASE / _W_MODEL additive mixture
# ════════════════════════════════════════════════════════════════

def _gate_multiplier(model_conf: float, sensitivity: float) -> float:
    """
    [v2] Multiplicative gating: map ML confidence to an adjustment coefficient for rule_score.

    model_conf ∈ [0.60, 1.00] → multiplier ∈ [1.00, 1 + sensitivity]  increase
    model_conf ∈ [0.40, 0.60) → multiplier = 1.00                      no intervention
    model_conf ∈ [0.00, 0.40) → multiplier ∈ [1 - sensitivity, 1.00)  decrease
    """
    if model_conf >= 0.60:
        return 1.0 + sensitivity * (model_conf - 0.60) / 0.40
    elif model_conf >= 0.40:
        return 1.0
    else:
        return 1.0 - sensitivity * (0.40 - model_conf) / 0.40


def _get_sensitivity(pattern: dict) -> float:
    """
    [v2] Return the ML influence sensitivity based on family and subgroup.

    candlestick Group A (single-candle patterns, rule system is already relatively reliable): 0.12
    candlestick Group B (multi-candle patterns, slightly higher)                         : 0.15
    chart reversal group (volume confirmation is secondary)                              : 0.12
    chart continuation group                                                             : 0.15
    chart breakout group (volume/post-confirmation is core, ML has the strongest impact) : 0.20
    """
    family = pattern.get("pattern_family", "")
    name   = pattern.get("pattern_name", "")

    if family == "candlestick":
        return 0.12 if name in {"Hammer", "Inverted Hammer", "Shooting Star"} else 0.15

    if family == "chart":
        if name in _CHART_REVERSAL_NAMES:
            return 0.12
        if name in _CHART_CONTINUATION_NAMES:
            return 0.15
        return 0.20   # breakout group

    return 0.12   # default


# ════════════════════════════════════════════════════════════════
#  Online interface
# ════════════════════════════════════════════════════════════════

def boost_all(scored_results: list[dict], ohlcv_df,
              interval: str = "1h") -> list[dict]:
    """
    Apply ML boost scoring to the pattern list output by scorer.

    [v2] Routing logic (chart + candlestick):
      1. boost_{family}_{slug}.pkl exists → use the per-pattern dedicated model
      2. Otherwise, boost_{family}_general.pkl exists → use the general model
      3. Neither exists / candlestick Group C → return unchanged

    [v2] Combination method: multiplicative gating
      final_score = base_score × _gate_multiplier(model_conf, sensitivity)
      Neutral interval [0.40, 0.60] does not intervene; high/low confidence slightly increases/decreases the score

    interval: K-line interval, which determines which subdirectory to load the model from
    """
    if not scored_results:
        return scored_results

    boosted = []
    for pattern in scored_results:
        family = pattern.get("pattern_family", "")
        name   = pattern.get("pattern_name", "")

        if family not in SUPPORTED_FAMILIES:
            boosted.append(pattern)
            continue

        # [v2] candlestick Group C does not use ML
        if family == "candlestick" and name in _CANDLESTICK_GROUP_C:
            boosted.append(pattern)
            continue

        slug        = _to_slug(name)
        per_key     = f"boost_{family}_{slug}"
        general_key = f"boost_{family}_general"
        has_per     = model_key_exists(per_key, interval)
        has_general = model_key_exists(general_key, interval)

        if not has_per and not has_general:
            boosted.append(pattern)
            continue

        # Fall back to the general model when the per-pattern model F1 is too low
        if has_per and get_model_f1(per_key, interval) < _PER_MODEL_F1_THRESHOLD and has_general:
            model_key = general_key
        else:
            model_key = per_key if has_per else general_key

        base_score = float(pattern.get("score", 0.5))
        model_conf = predict(pattern, ohlcv_df, model_key=model_key, interval=interval)

        if model_conf < 0:
            boosted.append(pattern)
            continue

        rec = pattern.copy()
        rec["base_score"]       = base_score
        rec["model_confidence"] = model_conf
        rec["boost_model"]      = model_key

        # [v2] Multiplicative gating: avoid double-counting base_score
        sensitivity = _get_sensitivity(rec)
        multiplier  = _gate_multiplier(model_conf, sensitivity)
        if multiplier == 1.0:
            rec["score"]         = base_score
            rec["boost_skipped"] = "neutral_confidence"
        else:
            rec["score"] = round(min(1.0, base_score * multiplier), 4)

        boosted.append(rec)

    return boosted


# ════════════════════════════════════════════════════════════════
#  Offline training
# ════════════════════════════════════════════════════════════════

def run_train_all(interval: str = "1h") -> dict:
    """
    Complete training pipeline for both chart and candlestick families.
    Save path: models/{interval}/
    """
    all_results: dict = {}

    _FAMILY_GROUP_A = {
        "chart":       GROUP_A_PATTERNS_CHART,
        "candlestick": GROUP_A_PATTERNS_CANDLESTICK,
    }

    for family in ["chart", "candlestick"]:
        group_a = _FAMILY_GROUP_A[family]
        print(f"\n{'═'*60}")
        print(f"  ML Boost Layer — {family.upper()} Training [{interval}]")
        print(f"  Group A: {len(group_a)} per-pattern dedicated models")
        print(f"{'═'*60}")

        per_results = []
        for pattern_name in group_a:
            print(f"\n── {pattern_name} [{interval}] ──")
            res = train_per_pattern(pattern_name, family=family, interval=interval)
            per_results.append(res)

        print(f"\n── General Model ({family} Group B [{interval}]) ──")
        gen_result = train_general(family=family, interval=interval)

        trained = [r for r in per_results if r.get("status") == "trained"]
        print(f"\n{'═'*60}")
        print(f"  {family.upper()} Training Summary [{interval}] (sorted by F1 descending)")
        print(f"{'═'*60}")
        print(f"  {'Pattern':<30} {'Model':<22} {'F1':>6} {'AUC':>6}")
        print(f"  {'-'*62}")
        for r in sorted(trained, key=lambda x: x.get("f1", 0), reverse=True):
            print(f"  {r['pattern_name']:<30} {r['model_name']:<22} "
                  f"{r.get('f1', 0):>6.4f} {r.get('auc', 0):>6.4f}")
        if gen_result.get("status") == "trained":
            print(f"  {'[General B]':<30} {gen_result['model_name']:<22} "
                  f"{gen_result.get('f1', 0):>6.4f}")
        print(f"{'═'*60}\n")

        all_results[family] = {"per_pattern": per_results, "general": gen_result}

    return all_results


def run_compare(pattern_name: str | None = None, family: str = "chart",
                interval: str = "1h") -> list[dict]:
    """Run multi-model comparison for a single pattern or the full dataset of the specified family."""
    return compare(family, pattern_name=pattern_name, interval=interval)


def _parse_context_horizons(raw: str | None, interval: str) -> list[int]:
    """Parse a comma-separated horizon list, or use the interval default grid."""
    if raw is None or raw == "default":
        return CONTEXT_HORIZON_GRID.get(interval, [1, 2, 3, 6])
    horizons = [int(part.strip()) for part in raw.split(",") if part.strip()]
    if not horizons:
        raise ValueError("--sweep-horizons must contain at least one integer")
    return horizons


def _parse_context_thresholds(raw: str | None, interval: str) -> list[float]:
    """Parse comma-separated label thresholds, or use a small interval grid."""
    if raw is None or raw == "default":
        defaults = {
            "1h":  [0.006, 0.008, 0.010, 0.012, 0.015],
            "1d":  [0.020, 0.025, 0.030, 0.035, 0.040],
            "1wk": [0.035, 0.040, 0.050, 0.060, 0.070],
        }
        return defaults.get(interval, [0.01, 0.02, 0.03])
    thresholds = [float(part.strip()) for part in raw.split(",") if part.strip()]
    if not thresholds:
        raise ValueError("--sweep-thresholds must contain at least one number")
    return thresholds


def print_context_status() -> None:
    """Print saved Context Predictor metadata for all supported intervals."""
    import joblib

    print("\n[boost_runner] Context Predictor model status")
    print(f"  Directory: {MODELS_DIR}")
    print(f"  {'interval':<8} {'exists':<7} {'dim':>5} {'horizon':>7} "
          f"{'thresh':>8} {'trend_after':>12} {'feature_version':<42} {'F1':>8}")
    for interval in ("1h", "1d", "1wk"):
        path = os.path.join(MODELS_DIR, f"context_predictor_{interval}.pkl")
        if not os.path.exists(path):
            print(f"  {interval:<8} {'no':<7}")
            continue
        try:
            entry = joblib.load(path)
            feature_cols = entry.get("feature_cols") or []
            threshold = entry.get("price_threshold")
            threshold_str = (
                f"{threshold:.4f}" if isinstance(threshold, (int, float)) else "N/A"
            )
            f1 = entry.get("f1")
            f1_str = f"{f1:.4f}" if isinstance(f1, (int, float)) else "N/A"
            print(f"  {interval:<8} {'yes':<7} {len(feature_cols):>5} "
                  f"{entry.get('price_horizon', 'N/A'):>7} "
                  f"{threshold_str:>8} "
                  f"{str(entry.get('use_trend_after', 'N/A')):>12} "
                  f"{str(entry.get('feature_version', 'legacy/unknown')):<42} "
                  f"{f1_str:>8}")
        except Exception as exc:
            print(f"  {interval:<8} {'error':<7} {str(exc)}")


# ════════════════════════════════════════════════════════════════
#  CLI
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ML Boost Layer — Offline Training / Diagnosis / Comparison"
    )
    parser.add_argument(
        "--mode",
        choices=[
            "diagnose", "train-all", "compare", "status",
            "train-context", "context-status",
        ],
        default="diagnose",
        help=("diagnose=diagnose learnability of each pattern  "
              "train-all=train all models  "
              "compare=multi-model comparison  "
              "status=view model file status  "
              "train-context=train the Task 2 context prediction model"),
    )
    parser.add_argument(
        "--pattern", default=None,
        help="Specify a single pattern in compare mode, such as 'Rectangle'",
    )
    parser.add_argument(
        "--family", default="chart", choices=["chart", "candlestick"],
        help="Pattern family to operate on, default is chart",
    )
    parser.add_argument(
        "--interval", default="1h", choices=["1h", "1d", "1wk"],
        help="K-line interval, which determines the model subdirectory, default is 1h",
    )
    parser.add_argument(
        "--context-horizon", type=int, default=None,
        help="train-context only: override label horizon in bars.",
    )
    parser.add_argument(
        "--context-threshold", type=float, default=None,
        help="train-context only: override label threshold as return pct.",
    )
    parser.add_argument(
        "--sweep-horizons", nargs="?", const="default", default=None,
        help=("train-context only: run a no-save horizon sweep. "
              "Use without value for the default grid, or pass e.g. 1,3,6."),
    )
    parser.add_argument(
        "--sweep-thresholds", nargs="?", const="default", default=None,
        help=("train-context only: run a no-save threshold sweep. "
              "Use without value for the default grid, or pass e.g. 0.008,0.01."),
    )
    parser.add_argument(
        "--no-trend-after", action="store_true",
        help="train-context only: zero out trend_after-derived features (default).",
    )
    parser.add_argument(
        "--use-trend-after", action="store_true",
        help=("train-context only: explicitly include trend_after-derived "
              "features. Ignored by the production-safe trainer."),
    )
    parser.add_argument(
        "--no-identity-features", action="store_true",
        help=("train-context only: disable P2 pattern identity/duration "
              "features and use the legacy 57D vector."),
    )
    parser.add_argument(
        "--raw-window-features", action="store_true",
        help=("train-context only: add backward-looking raw OHLCV window "
              "features for P2 ablation."),
    )
    args = parser.parse_args()

    if args.mode == "diagnose":
        diagnose_per_pattern(args.family, interval=args.interval)

    elif args.mode == "train-all":
        run_train_all(interval=args.interval)

    elif args.mode == "compare":
        run_compare(pattern_name=args.pattern, family=args.family,
                    interval=args.interval)

    elif args.mode == "train-context":
        if args.sweep_horizons is not None or args.sweep_thresholds is not None:
            horizons = (
                _parse_context_horizons(args.sweep_horizons, args.interval)
                if args.sweep_horizons is not None
                else [args.context_horizon]
            )
            if horizons == [None]:
                from pipeline.context_predictor import CONTEXT_PRICE_HORIZON
                horizons = [CONTEXT_PRICE_HORIZON.get(args.interval, 3)]
            thresholds = (
                _parse_context_thresholds(args.sweep_thresholds, args.interval)
                if args.sweep_thresholds is not None
                else [args.context_threshold]
            )
            if thresholds == [None]:
                from pipeline.context_predictor import CONTEXT_PRICE_THRESHOLD
                thresholds = [CONTEXT_PRICE_THRESHOLD[args.interval]]
            results = []
            for horizon in horizons:
                for threshold in thresholds:
                    results.append(train_context_model(
                        interval=args.interval,
                        price_horizon=horizon,
                        price_threshold=threshold,
                        save_model=False,
                        use_trend_after=False,
                        use_identity_features=not args.no_identity_features,
                        use_raw_window_features=args.raw_window_features,
                    ))
            print(f"\n[context_model/{args.interval}] Context sweep summary")
            print(f"  {'horizon':>7} {'thresh':>8} {'status':>16} "
                  f"{'n':>8} {'folds':>7} {'F1':>8}")
            for res in results:
                f1 = res.get("cv_f1")
                f1_str = f"{f1:.4f}" if isinstance(f1, (int, float)) else "N/A"
                threshold = res.get("price_threshold")
                threshold_str = (
                    f"{threshold:.4f}"
                    if isinstance(threshold, (int, float))
                    else "N/A"
                )
                print(f"  {res.get('price_horizon', 'N/A'):>7} "
                      f"{threshold_str:>8} "
                      f"{res.get('status', 'unknown'):>16} "
                      f"{res.get('n_samples', 0):>8} "
                      f"{res.get('n_folds', 0):>7} "
                      f"{f1_str:>8}")
        else:
            train_context_model(
                interval=args.interval,
                price_horizon=args.context_horizon,
                price_threshold=args.context_threshold,
                use_trend_after=False,
                use_identity_features=not args.no_identity_features,
                use_raw_window_features=args.raw_window_features,
            )

    elif args.mode == "context-status":
        print_context_status()

    elif args.mode == "status":
        print(f"\n[boost_runner] Model file status — interval={args.interval}")
        print(f"  Directory: {get_models_dir(args.interval)}")
        group_a_chart  = [f"boost_chart_{_to_slug(p)}"        for p in GROUP_A_PATTERNS_CHART]
        group_a_candle = [f"boost_candlestick_{_to_slug(p)}"  for p in GROUP_A_PATTERNS_CANDLESTICK]
        keys = (group_a_chart + ["boost_chart_general"]
                + group_a_candle + ["boost_candlestick_general"])
        for key in keys:
            mark = "OK" if model_key_exists(key, args.interval) else "missing"
            print(f"  {key:<45}: {mark}")