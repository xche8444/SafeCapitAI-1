"""Full retrain pipeline.

Run after Alpha Vantage news has been backfilled. Does:
  1. Time-sliced agent scoring on the new historical news (~13 weeks of buckets)
  2. Re-export dataset for each interval (triggers bridge.py lookahead-safe path)
  3. Re-train meta_learner for each interval
  4. Print before/after IC comparison

Usage:
    python -m scripts.full_retrain
    python -m scripts.full_retrain --skip-agent     # skip agent backfill if already done
    python -m scripts.full_retrain --intervals 1d   # only re-export + train 1d
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]   # Safeguard/
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

logger = logging.getLogger(__name__)

PERF_FILES = {
    "1h":  ROOT / "models" / "ensemble" / "1h"  / "performance.json",
    "1d":  ROOT / "models" / "ensemble" / "1d"  / "performance.json",
    "1wk": ROOT / "models" / "ensemble" / "1wk" / "performance.json",
}


def _read_perf(interval: str) -> dict | None:
    p = PERF_FILES[interval]
    if not p.exists():
        return None
    with open(p) as f:
        return json.load(f)


def _ic_summary(perf: dict | None) -> dict[str, float | None]:
    if perf is None:
        return {}
    ic = perf.get("factor_ic", {})
    return {k: ic.get(k) for k in ("ensemble", "context", "news", "social", "sentiment", "fundamentals")}


def _run(cmd: list[str]) -> int:
    logger.info("$ %s", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(ROOT.parent))
    if proc.returncode != 0:
        logger.error("FAILED: %s", " ".join(cmd))
    return proc.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-agent", action="store_true",
                        help="skip the time-sliced agent backfill step")
    parser.add_argument("--intervals", default="1h,1d,1wk")
    parser.add_argument("--bucket-days", type=int, default=7)
    args = parser.parse_args()

    intervals = [iv.strip() for iv in args.intervals.split(",") if iv.strip()]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # --- BEFORE snapshot
    before = {iv: _ic_summary(_read_perf(iv)) for iv in intervals}

    # --- Step 1: time-sliced agent backfill
    if not args.skip_agent:
        logger.info("=" * 60)
        logger.info("STEP 1: time-sliced agent backfill (this may take 30+ min)")
        logger.info("=" * 60)
        rc = _run([sys.executable, "-m", "Safeguard.news_analysis.agent.timesliced_backfill",
                   "--bucket-days", str(args.bucket_days)])
        if rc != 0:
            logger.warning("Agent backfill returned non-zero, continuing anyway.")

    # --- Step 2 + 3: export + train per interval
    for iv in intervals:
        logger.info("=" * 60)
        logger.info("STEP 2: export dataset for interval=%s", iv)
        logger.info("=" * 60)
        rc = _run([sys.executable, "-m", "Safeguard.ensemble_model.export_dataset", "--interval", iv])
        if rc != 0:
            logger.error("Export failed for %s, skipping train.", iv)
            continue

        logger.info("=" * 60)
        logger.info("STEP 3: train interval=%s", iv)
        logger.info("=" * 60)
        rc = _run([sys.executable, "-m", "Safeguard.ensemble_model.train",
                   "--interval", iv, "--from-export"])
        if rc != 0:
            logger.error("Train failed for %s.", iv)

    # --- AFTER snapshot + diff
    logger.info("=" * 60)
    logger.info("BEFORE vs AFTER IC")
    logger.info("=" * 60)
    after = {iv: _ic_summary(_read_perf(iv)) for iv in intervals}
    for iv in intervals:
        print(f"\n  {iv}:")
        keys = set(before[iv].keys()) | set(after[iv].keys())
        for k in sorted(keys):
            b = before[iv].get(k)
            a = after[iv].get(k)
            b_s = f"{b:+.3f}" if isinstance(b, (int, float)) else "—"
            a_s = f"{a:+.3f}" if isinstance(a, (int, float)) else "—"
            arrow = "  →  "
            delta = ""
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                d = a - b
                delta = f"   (Δ {d:+.3f})"
            print(f"    {k:14s} {b_s} {arrow} {a_s}{delta}")


if __name__ == "__main__":
    main()
