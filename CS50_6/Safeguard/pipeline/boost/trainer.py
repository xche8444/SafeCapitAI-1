"""
pipeline/boost/trainer.py — feature building, diagnosis, model training.
"""
from __future__ import annotations

import os
import sys
import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from datetime import timedelta

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "../.."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from db.connection import get_connection

from ._constants import (
    HORIZON, MIN_SAMPLES, TRAIN_RATIO, RANDOM_SEED,
    _DIR_ENC, _TREND_ENC, _NEUTRAL_CHART_PATTERNS,
    FEATURE_COLS, FEATURE_COLS_CANDLESTICK, FEATURE_COLS_CHART, _FAMILY_FEATURE_COLS,
    GROUP_A_PATTERNS_CHART, GROUP_A_PATTERNS_CANDLESTICK, GROUP_C_CANDLESTICK,
    _chart_group_enc, _to_slug, _PATTERN_NAME_ENC,
)
from .features import (
    _rsi, _atr_pct, _volume_ratio, _price_change_before, _volume_trend,
    _rsi_delta, _volume_contraction, _volume_breakout, _candle_shape,
    _macd_histogram, _bb_position, _pattern_tightness,
)
from .labels import _compute_outcome_adaptive, _compute_breakout_outcome
from .storage import _save_entry, get_models_dir, MODELS_DIR


_GROUP_A_MIN = 50
_GROUP_B_MIN = 20


# ════════════════════════════════════════════════════════════════
#  Feature building (offline, queries DB)
# ════════════════════════════════════════════════════════════════

def build_features(
    family: str,
    pattern_name: str | None = None,
    interval: str = "1h",
) -> pd.DataFrame:
    """
    Pull detected_patterns + market_data from DB, build feature matrix.

    [v2] Family-specific feature sets:
      - candlestick: independent market-structure features (no base_score/trend_enc)
                     auto-skips Group C (Doji/Spinning Top/Harami)
      - chart: price/volume features + group_enc; no base_score/trend_enc
      - others: legacy feature set (includes rule-layer outputs)

    Returns:
        DataFrame with per-family FEATURE_COLS_* + ["label", "ticker", "reference_time"]
    """
    backend_path = os.path.join(_ROOT, "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, backend_path)
    from service import get_market_data

    horizon   = HORIZON.get(family, 20)
    label_str = f"{family}[{interval}]" + (f"/{pattern_name}" if pattern_name else "")
    print(f"\n[boost/trainer] Building features: {label_str}, horizon={horizon} bars")

    conn = get_connection()
    cur  = conn.cursor()

    if pattern_name:
        cur.execute(
            """
            SELECT ticker, pattern_name, direction, reference_time,
                   score, duration_bars, trend_before, trend_after
            FROM detected_patterns
            WHERE pattern_family = %s AND pattern_name = %s
              AND time_interval  = %s
              AND score IS NOT NULL AND reference_time IS NOT NULL
            ORDER BY reference_time ASC
            """,
            (family, pattern_name, interval),
        )
    elif family == "candlestick":
        cur.execute(
            """
            SELECT ticker, pattern_name, direction, reference_time,
                   score, duration_bars, trend_before, trend_after
            FROM detected_patterns
            WHERE pattern_family = %s
              AND time_interval  = %s
              AND pattern_name != ALL(%s)
              AND score IS NOT NULL AND reference_time IS NOT NULL
            ORDER BY reference_time ASC
            """,
            (family, interval, list(GROUP_C_CANDLESTICK)),
        )
    else:
        cur.execute(
            """
            SELECT ticker, pattern_name, direction, reference_time,
                   score, duration_bars, trend_before, trend_after
            FROM detected_patterns
            WHERE pattern_family = %s
              AND time_interval  = %s
              AND score IS NOT NULL AND reference_time IS NOT NULL
            ORDER BY reference_time ASC
            """,
            (family, interval),
        )

    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        print(f"  [WARN] No {label_str} data in detected_patterns")
        return pd.DataFrame()

    patterns_df = pd.DataFrame(rows, columns=[
        "ticker", "pattern_name", "direction", "reference_time",
        "score", "duration_bars", "trend_before", "trend_after",
    ])
    patterns_df["reference_time"] = pd.to_datetime(patterns_df["reference_time"], utc=True)
    print(f"  Fetched {len(patterns_df)} {label_str} patterns from DB")

    records = []
    for ticker in patterns_df["ticker"].unique():
        sub   = patterns_df[patterns_df["ticker"] == ticker].copy()
        t_min = sub["reference_time"].min() - timedelta(days=30)
        t_max = sub["reference_time"].max() + timedelta(days=5)

        ohlcv = get_market_data(ticker, t_min, t_max)
        if ohlcv.empty:
            continue
        ohlcv["timestamp"] = pd.to_datetime(ohlcv["timestamp"], utc=True)
        ohlcv = ohlcv.sort_values("timestamp").reset_index(drop=True)
        ts_arr = ohlcv["timestamp"].values

        for _, pat in sub.iterrows():
            ref_time = pat["reference_time"]
            diffs    = np.abs((ts_arr - np.datetime64(ref_time)).astype("int64"))
            ref_idx  = int(np.argmin(diffs))

            if (family == "chart"
                    and pat["direction"] == "neutral"
                    and pat["pattern_name"] in _NEUTRAL_CHART_PATTERNS):
                label = _compute_breakout_outcome(ohlcv, ref_idx, family=family, interval=interval)
            else:
                label = _compute_outcome_adaptive(ohlcv, ref_idx, pat["direction"],
                                                   family=family, interval=interval)
            if label is None:
                continue

            close_arr         = ohlcv["close_price"].values.astype(float)
            dur               = int(pat["duration_bars"] or 1)
            pattern_start_idx = max(0, ref_idx - dur)

            if family == "candlestick":
                _br, _lw, _uw, _cr = _candle_shape(ohlcv, ref_idx)
                rec = {
                    "ticker":              ticker,
                    "reference_time":      ref_time,
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "volume_trend":        _volume_trend(ohlcv, ref_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "rsi_delta":           _rsi_delta(close_arr, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 4),
                    "body_ratio":          _br,
                    "lower_wick_ratio":    _lw,
                    "upper_wick_ratio":    _uw,
                    "candle_return":       _cr,
                    "label":               label,
                }
            elif family == "chart":
                rec = {
                    "ticker":              ticker,
                    "reference_time":      ref_time,
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "group_enc":           _chart_group_enc(pat["pattern_name"]),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "volume_contraction":  _volume_contraction(ohlcv, pattern_start_idx, ref_idx),
                    "volume_breakout":     _volume_breakout(ohlcv, ref_idx, pattern_start_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "rsi_delta":           _rsi_delta(close_arr, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 2),
                    "macd_hist":           _macd_histogram(close_arr, ref_idx),
                    "bb_position":         _bb_position(close_arr, ref_idx),
                    "pattern_tightness":   _pattern_tightness(ohlcv, pattern_start_idx, ref_idx),
                    "label":               label,
                }
            else:
                rec = {
                    "ticker":              ticker,
                    "reference_time":      ref_time,
                    "base_score":          float(pat["score"]),
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "trend_before_enc":    _TREND_ENC.get(pat["trend_before"], 0),
                    "trend_after_enc":     _TREND_ENC.get(pat["trend_after"], 0),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 2),
                    "label":               label,
                }
            records.append(rec)

    if not records:
        print("  [WARN] No usable training samples (all outcomes out of data range)")
        return pd.DataFrame()

    df = pd.DataFrame(records)
    feat_cols = _FAMILY_FEATURE_COLS.get(family, FEATURE_COLS)
    n_before = len(df)
    df = df.dropna(subset=feat_cols)
    if len(df) < n_before:
        print(f"  [NaN drop] removed {n_before - len(df)} rows, {len(df)} remaining")
    df = df.sort_values("reference_time").reset_index(drop=True)
    print(f"  Feature build done: {len(df)} samples | label dist: {df['label'].value_counts().to_dict()}")
    return df


# ════════════════════════════════════════════════════════════════
#  Diagnosis (offline)
# ════════════════════════════════════════════════════════════════

def diagnose_per_pattern(family: str = "chart", interval: str = "1h") -> list[dict]:
    """
    Per-pattern analysis report for the given family.
    Learnability threshold: minority class ≥ 15% AND samples ≥ GROUP_B_MIN.
    """
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT pattern_name, COUNT(*) as cnt,
               ROUND(AVG(score)::numeric, 3) as avg_score,
               MIN(reference_time), MAX(reference_time)
        FROM detected_patterns
        WHERE pattern_family = %s
          AND time_interval  = %s
          AND score IS NOT NULL
          AND reference_time IS NOT NULL
        GROUP BY pattern_name
        ORDER BY cnt DESC
        """,
        (family, interval),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        print(f"[diagnose] No {family}/{interval} data in detected_patterns")
        return []

    print(f"\n{'═'*70}")
    print(f"  Diagnosis — {family.upper()} patterns [{interval}]")
    print(f"{'═'*70}")
    print(f"  {'Pattern':<30} {'Count':>6} {'Group':>6} "
          f"{'Correct%':>9} {'Learnable':>10} {'AvgScore':>9}")
    print(f"  {'-'*68}")

    results = []
    for pattern_name, cnt, avg_score, t_min, t_max in rows:
        group      = "A" if cnt >= _GROUP_A_MIN else ("B" if cnt >= _GROUP_B_MIN else "C")
        feature_df = build_features(family, pattern_name=pattern_name, interval=interval)

        if feature_df.empty:
            correct_pct, learnable, note = None, False, "no outcome data"
        else:
            n_total        = len(feature_df)
            n_correct      = int(feature_df["label"].sum())
            correct_pct    = n_correct / n_total if n_total > 0 else 0.0
            minority_ratio = min(correct_pct, 1 - correct_pct)
            learnable      = (minority_ratio >= 0.15) and (n_total >= _GROUP_B_MIN)
            if minority_ratio < 0.15:
                note = f"skewed ({minority_ratio:.0%} minority)"
            elif n_total < _GROUP_B_MIN:
                note = "too few"
            else:
                note = "OK"

        correct_str   = f"{correct_pct:.1%}" if correct_pct is not None else "N/A"
        learnable_str = "YES" if learnable else "NO"
        print(f"  {pattern_name:<30} {cnt:>6} {group:>6} "
              f"{correct_str:>9} {learnable_str:>10}  {float(avg_score):>7.3f}"
              + (f"  [{note}]" if note != "OK" else ""))

        results.append({
            "pattern_name": pattern_name,
            "count":        cnt,
            "group":        group,
            "correct_pct":  correct_pct,
            "learnable":    learnable,
            "avg_score":    float(avg_score),
            "note":         note,
            "t_min":        str(t_min)[:10],
            "t_max":        str(t_max)[:10],
        })

    group_a     = [r for r in results if r["group"] == "A"]
    learnable_a = [r for r in group_a if r["learnable"]]
    skipped_a   = [r for r in group_a if not r["learnable"]]
    group_b     = [r for r in results if r["group"] == "B"]
    group_c     = [r for r in results if r["group"] == "C"]

    print(f"\n  {'─'*68}")
    print(f"  Group A (>={_GROUP_A_MIN} samples): {len(group_a)} patterns")
    print(f"    Individually trainable: {len(learnable_a)} — "
          + ", ".join(r["pattern_name"] for r in learnable_a))
    if skipped_a:
        print(f"    Skewed/skipped: {len(skipped_a)} — "
              + ", ".join(r["pattern_name"] for r in skipped_a))
    print(f"  Group B ({_GROUP_B_MIN}~{_GROUP_A_MIN-1} samples): {len(group_b)} → merged into general model")
    print(f"  Group C (<{_GROUP_B_MIN} samples): {len(group_c)} → merged into general model")
    print(f"{'═'*70}\n")
    return results


# ════════════════════════════════════════════════════════════════
#  Model comparison + training
# ════════════════════════════════════════════════════════════════

def _make_fresh_model(name: str, spw: float):
    """Return an untrained (model, scaler) pair. Scaler is None for tree-based models."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBClassifier

    if name == "XGBoost":
        return XGBClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            scale_pos_weight=spw, eval_metric="logloss",
            random_state=RANDOM_SEED, verbosity=0,
        ), None
    if name == "Random Forest":
        return RandomForestClassifier(
            n_estimators=200, max_depth=6, class_weight="balanced",
            random_state=RANDOM_SEED, n_jobs=-1,
        ), None
    if name == "Logistic Regression":
        return LogisticRegression(
            class_weight="balanced", max_iter=1000, random_state=RANDOM_SEED,
        ), StandardScaler()
    if name == "SVM":
        return SVC(
            kernel="rbf", class_weight="balanced",
            probability=True, random_state=RANDOM_SEED,
        ), StandardScaler()
    try:
        from lightgbm import LGBMClassifier
        if name == "LightGBM":
            return LGBMClassifier(
                n_estimators=200, max_depth=4, learning_rate=0.05,
                scale_pos_weight=spw, random_state=RANDOM_SEED, verbosity=-1,
            ), None
    except ImportError:
        pass
    raise ValueError(f"Unknown model name: {name}")


def _make_candidates(X_train, X_val, y_train, spw):
    """Build candidate model list. LR/SVM use StandardScaler; tree-based don't."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBClassifier

    scaler  = StandardScaler()
    X_tr_sc = scaler.fit_transform(X_train)
    X_va_sc = scaler.transform(X_val)

    candidates = [
        ("XGBoost", XGBClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            scale_pos_weight=spw, eval_metric="logloss",
            random_state=RANDOM_SEED, verbosity=0,
        ), X_train, X_val, None),
        ("Random Forest", RandomForestClassifier(
            n_estimators=200, max_depth=6, class_weight="balanced",
            random_state=RANDOM_SEED, n_jobs=-1,
        ), X_train, X_val, None),
        ("Logistic Regression", LogisticRegression(
            class_weight="balanced", max_iter=1000, random_state=RANDOM_SEED,
        ), X_tr_sc, X_va_sc, scaler),
        ("SVM", SVC(
            kernel="rbf", class_weight="balanced",
            probability=True, random_state=RANDOM_SEED,
        ), X_tr_sc, X_va_sc, scaler),
    ]
    try:
        from lightgbm import LGBMClassifier
        candidates.append(("LightGBM", LGBMClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            scale_pos_weight=spw, random_state=RANDOM_SEED, verbosity=-1,
        ), X_train, X_val, None))
    except ImportError:
        pass
    return candidates


def _eval_one(name: str, model, X_train, y_train, X_val, y_val) -> dict:
    from sklearn.metrics import (
        accuracy_score, precision_score, recall_score, f1_score, roc_auc_score,
    )
    model.fit(X_train, y_train)
    y_pred = model.predict(X_val)
    auc = 0.0
    if hasattr(model, "predict_proba") and len(np.unique(y_val)) > 1:
        try:
            auc = roc_auc_score(y_val, model.predict_proba(X_val)[:, 1])
        except Exception:
            pass
    return {
        "model_name":    name,
        "trained_model": model,
        "accuracy":  accuracy_score(y_val, y_pred),
        "precision": precision_score(y_val, y_pred, zero_division=0),
        "recall":    recall_score(y_val, y_pred, zero_division=0),
        "f1":        f1_score(y_val, y_pred, zero_division=0),
        "auc":       round(auc, 4),
    }


def compare(family: str, pattern_name: str | None = None,
            interval: str = "1h") -> list[dict]:
    """
    TimeSeriesSplit(5-fold) cross-validation comparison of multiple models.
    Returns results sorted by mean F1 desc. Does NOT include trained_model.
    [v3] Replaces train_test_split to eliminate time leakage.
    """
    from sklearn.model_selection import TimeSeriesSplit

    label_str  = f"{pattern_name or family}[{interval}]"
    feature_df = build_features(family, pattern_name=pattern_name, interval=interval)
    if feature_df.empty or len(feature_df) < MIN_SAMPLES:
        print(f"  [SKIP] {label_str}: insufficient samples")
        return []

    cols = _FAMILY_FEATURE_COLS.get(family, FEATURE_COLS)
    X   = feature_df[cols].values.astype(float)
    y   = feature_df["label"].values.astype(int)
    spw = (y == 0).sum() / max((y == 1).sum(), 1)

    tscv        = TimeSeriesSplit(n_splits=5)
    fold_scores: dict[str, list[dict]] = {}

    print(f"\n[boost/trainer] compare (TimeSeriesSplit×5) — {label_str}  (n={len(X)})")

    for train_idx, val_idx in tscv.split(X):
        X_tr, X_va = X[train_idx], X[val_idx]
        y_tr, y_va = y[train_idx], y[val_idx]
        if len(np.unique(y_tr)) < 2 or len(np.unique(y_va)) < 2:
            continue
        for name, model, Xtr, Xva, _ in _make_candidates(X_tr, X_va, y_tr, spw):
            res = _eval_one(name, model, Xtr, y_tr, Xva, y_va)
            fold_scores.setdefault(name, []).append(res)

    if not fold_scores:
        print(f"  [SKIP] {label_str}: no valid folds (single-class labels)")
        return []

    results = []
    for name, folds in fold_scores.items():
        avg = {k: float(np.mean([f[k] for f in folds]))
               for k in ("accuracy", "precision", "recall", "f1", "auc")}
        results.append({"model_name": name, **avg})
    results.sort(key=lambda r: r["f1"], reverse=True)

    print(f"\n  {'Model':<22} {'Acc':>7} {'Prec':>7} {'Rec':>7} {'F1':>7} {'AUC':>7}")
    print(f"  {'-'*55}")
    for r in results:
        mark = " <- best" if r is results[0] else ""
        print(f"  {r['model_name']:<22} {r['accuracy']:>7.2%} {r['precision']:>7.4f} "
              f"{r['recall']:>7.4f} {r['f1']:>7.4f} {r['auc']:>7.4f}{mark}")
    return results


def train_per_pattern(pattern_name: str, family: str = "chart",
                      interval: str = "1h") -> dict:
    """
    TimeSeriesSplit comparison for a single Group A pattern; best model is
    retrained on full data and saved. [v3] Full-data fit eliminates leakage.
    """
    results = compare(family, pattern_name=pattern_name, interval=interval)
    if not results:
        return {"pattern_name": pattern_name, "status": "insufficient_data"}

    best_name = results[0]["model_name"]
    best_f1   = results[0]["f1"]
    slug = _to_slug(pattern_name)
    key  = f"boost_{family}_{slug}"

    feature_df = build_features(family, pattern_name=pattern_name, interval=interval)
    cols = _FAMILY_FEATURE_COLS.get(family, FEATURE_COLS)
    X   = feature_df[cols].values.astype(float)
    y   = feature_df["label"].values.astype(int)
    spw = (y == 0).sum() / max((y == 1).sum(), 1)

    model, scaler = _make_fresh_model(best_name, spw)
    X_fit = scaler.fit_transform(X) if scaler is not None else X
    model.fit(X_fit, y)

    path = _save_entry(key, model, scaler, best_name, cols, f1=best_f1, interval=interval)
    print(f"  [{pattern_name}/{interval}] best={best_name}  F1={best_f1:.4f}  saved → {path}")

    return {
        "pattern_name": pattern_name,
        "status":       "trained",
        "model_name":   best_name,
        "model_key":    key,
        "interval":     interval,
        "n_samples":    len(feature_df),
        "f1":           best_f1,
    }


def train_general(family: str = "chart", interval: str = "1h") -> dict:
    """
    Train general model (Group B/C merged). [v3] TimeSeriesSplit CV selects
    best model, then refit on full data. Saves models/{interval}/boost_{family}_general.pkl.
    """
    backend_path = os.path.join(_ROOT, "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, backend_path)
    from service import get_market_data

    if family == "candlestick":
        excluded = list(set(GROUP_A_PATTERNS_CANDLESTICK) | GROUP_C_CANDLESTICK)
    else:
        excluded = list(GROUP_A_PATTERNS_CHART)

    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT ticker, pattern_name, direction, reference_time,
               score, duration_bars, trend_before, trend_after
        FROM detected_patterns
        WHERE pattern_family  = %s
          AND time_interval   = %s
          AND pattern_name != ALL(%s)
          AND score IS NOT NULL AND reference_time IS NOT NULL
        ORDER BY reference_time ASC
        """,
        (family, interval, excluded),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        print(f"  [SKIP] No {family}/{interval} Group B/C data")
        return {"status": "no_data"}

    patterns_df = pd.DataFrame(rows, columns=[
        "ticker", "pattern_name", "direction", "reference_time",
        "score", "duration_bars", "trend_before", "trend_after",
    ])

    # pattern_name integer encoding per interval
    if interval not in _PATTERN_NAME_ENC:
        _PATTERN_NAME_ENC[interval] = {}
    enc_map = _PATTERN_NAME_ENC[interval]
    for pn in patterns_df["pattern_name"].unique():
        if pn not in enc_map:
            enc_map[pn] = len(enc_map)

    base_cols    = _FAMILY_FEATURE_COLS.get(family, FEATURE_COLS)
    general_cols = base_cols + ["pattern_name_enc"]

    records = []
    for ticker in patterns_df["ticker"].unique():
        sub   = patterns_df[patterns_df["ticker"] == ticker]
        t_min = sub["reference_time"].apply(pd.Timestamp).min() - timedelta(days=30)
        t_max = sub["reference_time"].apply(pd.Timestamp).max() + timedelta(days=5)
        ohlcv = get_market_data(ticker, t_min, t_max)
        if ohlcv.empty:
            continue
        ohlcv["timestamp"] = pd.to_datetime(ohlcv["timestamp"], utc=True)
        ohlcv = ohlcv.sort_values("timestamp").reset_index(drop=True)
        ts_arr = ohlcv["timestamp"].values

        for _, pat in sub.iterrows():
            ref_time = pd.Timestamp(pat["reference_time"])
            if ref_time.tzinfo is None:
                ref_time = ref_time.tz_localize("UTC")
            diffs   = np.abs((ts_arr - np.datetime64(ref_time)).astype("int64"))
            ref_idx = int(np.argmin(diffs))

            if (family == "chart"
                    and pat["direction"] == "neutral"
                    and pat["pattern_name"] in _NEUTRAL_CHART_PATTERNS):
                label = _compute_breakout_outcome(ohlcv, ref_idx, family=family, interval=interval)
            else:
                label = _compute_outcome_adaptive(ohlcv, ref_idx, pat["direction"],
                                                   family=family, interval=interval)
            if label is None:
                continue

            close_arr         = ohlcv["close_price"].values.astype(float)
            dur               = int(pat["duration_bars"] or 1)
            pattern_start_idx = max(0, ref_idx - dur)

            if family == "candlestick":
                _br, _lw, _uw, _cr = _candle_shape(ohlcv, ref_idx)
                rec = {
                    "reference_time":      ref_time,
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "volume_trend":        _volume_trend(ohlcv, ref_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "rsi_delta":           _rsi_delta(close_arr, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 4),
                    "body_ratio":          _br,
                    "lower_wick_ratio":    _lw,
                    "upper_wick_ratio":    _uw,
                    "candle_return":       _cr,
                    "pattern_name_enc":    enc_map.get(pat["pattern_name"], -1),
                    "label":               label,
                }
            elif family == "chart":
                rec = {
                    "reference_time":      ref_time,
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "group_enc":           _chart_group_enc(pat["pattern_name"]),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "volume_contraction":  _volume_contraction(ohlcv, pattern_start_idx, ref_idx),
                    "volume_breakout":     _volume_breakout(ohlcv, ref_idx, pattern_start_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "rsi_delta":           _rsi_delta(close_arr, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 2),
                    "macd_hist":           _macd_histogram(close_arr, ref_idx),
                    "bb_position":         _bb_position(close_arr, ref_idx),
                    "pattern_tightness":   _pattern_tightness(ohlcv, pattern_start_idx, ref_idx),
                    "pattern_name_enc":    enc_map.get(pat["pattern_name"], -1),
                    "label":               label,
                }
            else:
                rec = {
                    "reference_time":      ref_time,
                    "base_score":          float(pat["score"]),
                    "duration_bars":       dur,
                    "direction_enc":       _DIR_ENC.get(pat["direction"], 0),
                    "trend_before_enc":    _TREND_ENC.get(pat["trend_before"], 0),
                    "trend_after_enc":     _TREND_ENC.get(pat["trend_after"], 0),
                    "volume_ratio":        _volume_ratio(ohlcv, ref_idx),
                    "atr_pct":             _atr_pct(ohlcv, ref_idx),
                    "rsi":                 _rsi(close_arr[: ref_idx + 1]),
                    "price_change_before": _price_change_before(ohlcv, ref_idx, dur * 2),
                    "pattern_name_enc":    enc_map.get(pat["pattern_name"], -1),
                    "label":               label,
                }
            records.append(rec)

    if not records or len(records) < MIN_SAMPLES:
        print(f"  [SKIP] General model insufficient samples ({len(records)} < {MIN_SAMPLES})")
        return {"status": "insufficient_data", "n_samples": len(records)}

    feature_df = pd.DataFrame(records)
    n_before = len(feature_df)
    feature_df = feature_df.dropna(subset=general_cols)
    if len(feature_df) < n_before:
        print(f"  [NaN drop] removed {n_before - len(feature_df)} rows, {len(feature_df)} remaining")
    feature_df = feature_df.sort_values("reference_time").reset_index(drop=True)
    print(f"\n[boost/trainer] train_general ({family}/{interval}): {len(feature_df)} samples")

    X   = feature_df[general_cols].values.astype(float)
    y   = feature_df["label"].values.astype(int)
    spw = (y == 0).sum() / max((y == 1).sum(), 1)

    from sklearn.model_selection import TimeSeriesSplit
    tscv        = TimeSeriesSplit(n_splits=5)
    fold_scores: dict[str, list[dict]] = {}

    for train_idx, val_idx in tscv.split(X):
        X_tr, X_va = X[train_idx], X[val_idx]
        y_tr, y_va = y[train_idx], y[val_idx]
        if len(np.unique(y_tr)) < 2 or len(np.unique(y_va)) < 2:
            continue
        for name, model, Xtr, Xva, _ in _make_candidates(X_tr, X_va, y_tr, spw):
            res = _eval_one(name, model, Xtr, y_tr, Xva, y_va)
            fold_scores.setdefault(name, []).append(res)
            print(f"  {name:<22} F1={res['f1']:.4f}  AUC={res['auc']:.4f}")

    if not fold_scores:
        print("  [SKIP] General model: no valid folds")
        return {"status": "insufficient_data"}

    results_cmp = [
        {"model_name": n,
         "f1":  float(np.mean([f["f1"]  for f in folds])),
         "auc": float(np.mean([f["auc"] for f in folds]))}
        for n, folds in fold_scores.items()
    ]
    results_cmp.sort(key=lambda r: r["f1"], reverse=True)
    best = results_cmp[0]

    best_model, best_scaler = _make_fresh_model(best["model_name"], spw)
    X_fit = best_scaler.fit_transform(X) if best_scaler is not None else X
    best_model.fit(X_fit, y)

    key  = f"boost_{family}_general"
    path = _save_entry(key, best_model, best_scaler,
                       best["model_name"], general_cols,
                       f1=best["f1"], interval=interval)

    import joblib
    enc_path = os.path.join(get_models_dir(interval), f"{key}_enc.pkl")
    joblib.dump(enc_map, enc_path)

    print(f"\n  General model ({family}/{interval}): best={best['model_name']}  "
          f"F1={best['f1']:.4f}  saved → {path}")
    return {
        "status":     "trained",
        "model_key":  key,
        "interval":   interval,
        "model_name": best["model_name"],
        "n_samples":  len(feature_df),
        "f1":         best["f1"],
    }
