"""
ensemble_model/export_dataset.py

Exports the STEP-1 feature matrices to local parquet with per-ticker
checkpointing — if the process is interrupted, restarting continues from
the last completed ticker instead of starting over.

Usage (from Safeguard/ directory):

  # Build from DB, save checkpoint after every ticker, write parquet at end
  python -m ensemble_model.export_dataset --interval 1h

  # If interrupted: just re-run the same command — already-done tickers are skipped
  python -m ensemble_model.export_dataset --interval 1h

  # All tickers already done but parquet not written yet (e.g. crash at very end):
  python -m ensemble_model.export_dataset --interval 1h --to-parquet-only

  # Train from saved parquet (no DB needed):
  python -m ensemble_model.train --interval 1h --from-export

Output files written to data/ensemble/:
  X_ctx_{interval}.parquet       context predictor probabilities  (N, 3)
  X_sent_{interval}.parquet      sentiment features               (N, 5)
  X_fund_{interval}.parquet      fundamentals features            (N, 16)
  y_{interval}.parquet           forward-return labels            (N,)
  ref_times_{interval}.parquet   UTC reference_time per row       (N,)

Checkpoint (auto-managed, local only):
  data/ensemble/cache_{interval}.pkl   — dict with completed tickers + all rows so far
"""
from __future__ import annotations

import argparse
import logging
import os
import pickle
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from ensemble_model.bridge import CTX_FEATURE_COLS, SENT_FEATURE_COLS
from ensemble_model.feature_extractor import FUNDAMENTALS_FEATURE_COLS
from ensemble_model.dataset_builder import (
    _main_conn, _news_conn,
    _fetch_patterns, _fetch_ohlcv,
    _fetch_financial_metrics, _fetch_qualitative_risk,
    _fetch_yf_financial_history, _fetch_yf_earnings_history,
    _process_ticker,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ensemble_model.export")

OUT_DIR = Path(__file__).parent.parent / "data" / "ensemble"


def _write_feature_frame(df: pd.DataFrame, stem: str) -> None:
    """
    Persist a feature frame. Prefer parquet when pyarrow/fastparquet exists;
    otherwise fall back to pickle so training can continue in lightweight envs.
    """
    parquet_path = OUT_DIR / f"{stem}.parquet"
    try:
        df.to_parquet(parquet_path, index=False)
    except ImportError as exc:
        pickle_path = OUT_DIR / f"{stem}.pkl"
        df.to_pickle(pickle_path)
        logger.warning(
            "Parquet engine unavailable (%s). Saved pickle fallback -> %s",
            exc.__class__.__name__,
            pickle_path,
        )


# ── Checkpoint helpers ────────────────────────────────────────────────────────

def _ckpt_path(interval: str) -> Path:
    return OUT_DIR / f"cache_{interval}.pkl"


def _load_ckpt(interval: str) -> dict:
    """Load checkpoint or return a fresh empty state."""
    path = _ckpt_path(interval)
    if path.exists():
        with open(path, "rb") as f:
            state = pickle.load(f)
        n_done = len(state.get("completed", set()))
        n_rows = len(state.get("labels", []))
        logger.info("Checkpoint loaded: %d tickers done, %d rows accumulated", n_done, n_rows)
        return state
    return {
        "completed": set(),
        "ctx_rows": [],
        "sent_rows": [],
        "fund_rows": [],
        "labels": [],
        "fwd_rets": [],
        "meta_rows": [],
    }


def _save_ckpt(interval: str, state: dict) -> None:
    path = _ckpt_path(interval)
    with open(path, "wb") as f:
        pickle.dump(state, f)


# ── Parquet writer ────────────────────────────────────────────────────────────

def _rows_to_parquet(interval: str, ctx_rows: list, sent_rows: list,
                     fund_rows: list, labels: list, fwd_rets: list,
                     meta_rows: list | None = None) -> None:
    ctx_df         = pd.DataFrame(ctx_rows)
    ref_times      = pd.Series(ctx_df["_reference_time"].values, name="reference_time")
    X_ctx          = ctx_df[CTX_FEATURE_COLS].fillna(1 / 3)
    X_sent         = pd.DataFrame(sent_rows, columns=SENT_FEATURE_COLS).fillna(0.5)
    X_fund         = pd.DataFrame(fund_rows, columns=FUNDAMENTALS_FEATURE_COLS).fillna(0.0)
    y              = pd.Series(labels, name="label", dtype=int)
    future_returns = pd.Series(fwd_rets, name="future_return", dtype=float)
    meta = pd.DataFrame(meta_rows or [])
    if meta.empty:
        meta = pd.DataFrame({
            "ticker": ["UNKNOWN"] * len(y),
            "reference_time": ref_times,
        })

    _write_feature_frame(X_ctx, f"X_ctx_{interval}")
    _write_feature_frame(X_sent, f"X_sent_{interval}")
    _write_feature_frame(X_fund, f"X_fund_{interval}")
    _write_feature_frame(y.to_frame(), f"y_{interval}")
    _write_feature_frame(ref_times.to_frame(), f"ref_times_{interval}")
    _write_feature_frame(future_returns.to_frame(), f"future_returns_{interval}")
    _write_feature_frame(meta, f"meta_{interval}")

    logger.info("Parquet files saved → %s", OUT_DIR)
    logger.info("  X_ctx      : %s", X_ctx.shape)
    logger.info("  X_sent     : %s", X_sent.shape)
    logger.info("  X_fund     : %s", X_fund.shape)
    logger.info("  y dist     : %s", y.value_counts().sort_index().to_dict())
    logger.info("  meta       : %s", meta.shape)
    logger.info("  time range : %s → %s", ref_times.min(), ref_times.max())


# ── Main export logic ─────────────────────────────────────────────────────────

def export(interval: str, min_score: float = 0.0, to_parquet_only: bool = False) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    state     = _load_ckpt(interval)
    completed = state["completed"]   # set of ticker strings already processed
    ctx_rows  = state["ctx_rows"]
    sent_rows = state["sent_rows"]
    fund_rows = state["fund_rows"]
    labels    = state["labels"]
    fwd_rets  = state.get("fwd_rets", [])
    meta_rows = state.get("meta_rows", [])

    # ── --to-parquet-only: skip DB, just convert existing checkpoint ──────
    if to_parquet_only:
        if not labels:
            logger.error("Checkpoint is empty — run without --to-parquet-only first.")
            sys.exit(1)
        logger.info("--to-parquet-only: converting %d rows to parquet.", len(labels))
        _rows_to_parquet(interval, ctx_rows, sent_rows, fund_rows, labels, fwd_rets, meta_rows)
        return

    # ── Fetch pattern list from DB (need this to know which tickers exist) ─
    conn = _main_conn()
    patterns = _fetch_patterns(conn, interval, min_score)
    if patterns.empty:
        logger.error("No patterns found for interval=%s", interval)
        sys.exit(1)

    ticker_groups = [(t, g) for t, g in patterns.groupby("ticker")]
    n_total       = len(ticker_groups)
    remaining     = [(t, g) for t, g in ticker_groups if t not in completed]
    n_done        = n_total - len(remaining)

    logger.info("Tickers: %d total | %d done | %d remaining",
                n_total, n_done, len(remaining))

    if not remaining:
        logger.info("All tickers already processed — writing parquet.")
        _rows_to_parquet(interval, ctx_rows, sent_rows, fund_rows, labels, fwd_rets, meta_rows)
        return

    nc_url = os.environ.get("DATABASE_URL_NEWS")

    # ── Progress bar ──────────────────────────────────────────────────────
    try:
        from tqdm import tqdm as _tqdm
        pbar = _tqdm(remaining, desc=f"export [{interval}]",
                     unit="ticker", dynamic_ncols=True,
                     initial=n_done, total=n_total)
    except ImportError:
        pbar = None
        logger.info("(install tqdm for a progress bar)")

    iterable = pbar if pbar is not None else remaining

    for ticker, grp in iterable:
        t0 = time.time()

        # Reconnect both DBs every ticker to avoid SSL timeout
        try:
            conn.close()
        except Exception:
            pass
        conn = _main_conn()
        nc   = _news_conn() if nc_url else None

        grp      = grp.sort_values("reference_time").reset_index(drop=True)
        n_pat    = len(grp)
        pat_list = grp.to_dict("records")

        metrics_data = _fetch_financial_metrics(conn, ticker)
        risk_score   = _fetch_qualitative_risk(conn, ticker)
        fin_hist     = _fetch_yf_financial_history(ticker)
        yf_earnings  = _fetch_yf_earnings_history(ticker)
        ohlcv = _fetch_ohlcv(conn, ticker, interval)
        if ohlcv.empty:
            logger.warning("%s — no OHLCV, skipping", ticker)
        else:
            ctx_t, sent_t, fund_t, labels_t, frets_t, meta_t = _process_ticker(
                ticker, pat_list, ohlcv, nc, interval,
                metrics_data=metrics_data, risk_score=risk_score,
                fin_hist=fin_hist, yf_earnings=yf_earnings,
            )
            n_labeled = len(labels_t)

            ctx_rows.extend(ctx_t)
            sent_rows.extend(sent_t)
            fund_rows.extend(fund_t)
            labels.extend(labels_t)
            fwd_rets.extend(frets_t)
            meta_rows.extend(meta_t)

            elapsed = time.time() - t0
            msg = f"{ticker}: {n_labeled}/{n_pat} labeled ({elapsed:.1f}s) | total {len(labels)}"
            if pbar:
                pbar.set_postfix_str(msg)
            else:
                logger.info(msg)

        # Mark ticker done and save checkpoint — even if OHLCV was missing
        completed.add(ticker)
        state.update({
            "completed": completed,
            "ctx_rows":  ctx_rows,
            "sent_rows": sent_rows,
            "fund_rows": fund_rows,
            "labels":    labels,
            "fwd_rets":  fwd_rets,
            "meta_rows": meta_rows,
        })
        _save_ckpt(interval, state)

        if nc:
            try:
                nc.close()
            except Exception:
                pass

    if pbar:
        pbar.close()

    try:
        conn.close()
    except Exception:
        pass

    if not labels:
        logger.error("No labeled samples — check DB contents.")
        sys.exit(1)

    _rows_to_parquet(interval, ctx_rows, sent_rows, fund_rows, labels, fwd_rets, meta_rows)
    logger.info("Done. To retrain: python -m ensemble_model.train --interval %s --from-export",
                interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Export dataset to parquet with per-ticker checkpointing"
    )
    parser.add_argument("--interval",        default="1h", choices=["1h", "1d", "1wk"])
    parser.add_argument("--min-score",       type=float, default=0.0)
    parser.add_argument("--to-parquet-only", action="store_true",
                        help="Convert existing checkpoint to parquet without querying DB")
    args = parser.parse_args()
    export(args.interval, args.min_score, args.to_parquet_only)
