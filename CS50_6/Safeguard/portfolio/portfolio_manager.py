"""Portfolio manager — turns per-ticker scores into target weights.

Pure-function design: given today's score map and (optionally) current
holdings, produce a target-weight map. The backtest engine then
diff's targets vs current to derive trades.

Score convention:
  Each ticker has a score in [0, 1] where 0.5 is neutral. This matches
  the ensemble's "positive probability" output (sub_scores or
  probabilities["positive"]).

Decision logic (see config.py for tunables):
  1. Sort tickers by score, descending.
  2. Filter to scores >= min_score_to_enter.
  3. Keep top-K (capped by max_positions).
  4. Equal-weight (or score-weighted) those K, respecting:
        - max_weight_per_position cap
        - cash_reserve floor (so weights never sum > 1 - cash_reserve)
  5. Anything currently held but no longer in target → weight 0 (exit).

This is the framework version: deterministic and simple. Later iterations
can layer on momentum / volatility / sector caps without changing the
interface.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, Optional

from .config import PortfolioConfig

logger = logging.getLogger(__name__)


@dataclass
class PortfolioDecision:
    """Output of a single rebalance step."""
    target_weights: Dict[str, float] = field(default_factory=dict)   # {ticker: weight in [0,1]}
    actions: Dict[str, str] = field(default_factory=dict)            # {ticker: 'enter'|'exit'|'hold'|'adjust'}
    notes: list[str] = field(default_factory=list)


class PortfolioManager:
    def __init__(self, config: Optional[PortfolioConfig] = None):
        self.config = config or PortfolioConfig()

    def decide(
        self,
        scores: Dict[str, float],
        current_weights: Optional[Dict[str, float]] = None,
    ) -> PortfolioDecision:
        """Compute next-period target weights given today's scores.

        Parameters
        ----------
        scores          : {ticker: score in [0,1]}
        current_weights : {ticker: weight in [0,1]}, what we already hold.
                          Pass None on first day.
        """
        current_weights = current_weights or {}
        cfg = self.config
        decision = PortfolioDecision()

        # 1. Rank by score (descending)
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

        # 2. Eligibility — keep scores >= min_score_to_enter
        eligible_for_entry = [t for t, s in ranked if s >= cfg.min_score_to_enter]

        # Held tickers can stay even below entry threshold, as long as still above hold threshold
        held = set(current_weights.keys())
        eligible_to_keep = {
            t for t, s in scores.items()
            if t in held and s >= cfg.min_score_to_hold
        }

        # 3. Build candidate set (top entries + retain-eligible holds), cap by max_positions
        candidates: list[str] = []
        for t in eligible_for_entry:
            if t not in candidates:
                candidates.append(t)
            if len(candidates) >= cfg.max_positions:
                break
        # Add holds that didn't make the cut but qualify
        for t in eligible_to_keep:
            if t not in candidates and len(candidates) < cfg.max_positions:
                candidates.append(t)

        # 4. Allocate weights to candidates
        deployable = 1.0 - cfg.cash_reserve
        if not candidates:
            decision.notes.append("no candidates pass entry/hold thresholds; holding cash")
            target = {}
        elif cfg.equal_weight:
            per = min(deployable / len(candidates), cfg.max_weight_per_position)
            target = {t: per for t in candidates}
        else:
            # Score-weighted: scale each candidate's score above 0.5 as its weight signal
            raw = {t: max(scores[t] - 0.5, 0.0) for t in candidates}
            total = sum(raw.values())
            if total <= 0:
                per = min(deployable / len(candidates), cfg.max_weight_per_position)
                target = {t: per for t in candidates}
            else:
                target = {
                    t: min(deployable * (w / total), cfg.max_weight_per_position)
                    for t, w in raw.items()
                }

        # 5. Build action map for reporting
        targets_keys = set(target.keys())
        for t in targets_keys | held:
            cur_w = current_weights.get(t, 0.0)
            tgt_w = target.get(t, 0.0)
            if cur_w == 0.0 and tgt_w > 0.0:
                decision.actions[t] = "enter"
            elif cur_w > 0.0 and tgt_w == 0.0:
                decision.actions[t] = "exit"
            elif abs(tgt_w - cur_w) >= cfg.rebalance_threshold:
                decision.actions[t] = "adjust"
            else:
                # Keep target at current to avoid unnecessary trading
                target[t] = cur_w
                decision.actions[t] = "hold"

        decision.target_weights = target
        return decision


# ── convenience function ──────────────────────────────────────────────────────

def decide_targets(
    scores: Dict[str, float],
    current_weights: Optional[Dict[str, float]] = None,
    config: Optional[PortfolioConfig] = None,
) -> PortfolioDecision:
    """One-shot wrapper for callers who don't want to manage a Manager instance."""
    return PortfolioManager(config).decide(scores, current_weights)
