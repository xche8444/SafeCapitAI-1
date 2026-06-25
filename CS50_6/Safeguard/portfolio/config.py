"""Default portfolio rules.

Override at construction time:
    PortfolioConfig(max_positions=3, min_score_to_enter=0.7)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PortfolioConfig:
    # Position sizing
    max_positions: int = 5            # never hold more tickers than this
    max_weight_per_position: float = 0.30
    cash_reserve: float = 0.10        # always keep at least 10% in cash
    equal_weight: bool = True         # if True, give every chosen ticker the same weight

    # Entry rules (scores are in [0, 1] where 0.5 = neutral, see notes)
    min_score_to_enter: float = 0.55  # don't open unless score >= this
    min_score_to_hold: float = 0.45   # exit if already-held drops below this

    # Friction (for backtest; live trading would estimate these per venue)
    commission_per_trade: float = 0.0005   # 5 bps
    slippage_per_trade: float = 0.0005     # 5 bps
    rebalance_threshold: float = 0.05      # don't trade unless target ≠ current by ≥ 5%

    def __post_init__(self) -> None:
        # Sanity checks — fail loud on bad config
        assert 1 <= self.max_positions <= 21
        assert 0.0 < self.max_weight_per_position <= 1.0
        assert 0.0 <= self.cash_reserve < 1.0
        assert 0.0 <= self.min_score_to_hold <= self.min_score_to_enter <= 1.0
