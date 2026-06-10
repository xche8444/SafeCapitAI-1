from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.services.peer_risk_constellation_service import select_peer_constellation_axis_pair


class PeerRiskConstellationServiceTests(unittest.TestCase):
    def test_axis_selection_prefers_pair_with_largest_valid_peer_count(self) -> None:
        selected_scores = {"liquidity": 10, "debt": 20, "refinancing": 30}
        peer_scores = [
            {"liquidity": 11, "debt": 21, "refinancing": None},
            {"liquidity": 12, "debt": None, "refinancing": 32},
            {"liquidity": 13, "debt": None, "refinancing": 33},
            {"liquidity": 14, "debt": None, "refinancing": 34},
            {"liquidity": None, "debt": 25, "refinancing": 35},
        ]

        axis_pair = select_peer_constellation_axis_pair(
            selected_scores=selected_scores,
            peer_scores=peer_scores,
        )

        self.assertEqual(axis_pair, ("liquidity", "refinancing"))

    def test_axis_selection_uses_configured_tie_break_order(self) -> None:
        selected_scores = {"liquidity": 10, "debt": 20, "refinancing": 30}
        peer_scores = [
            {"liquidity": 11, "debt": 21, "refinancing": None},
            {"liquidity": 12, "debt": 22, "refinancing": None},
            {"liquidity": 13, "debt": None, "refinancing": 33},
            {"liquidity": 14, "debt": None, "refinancing": 34},
        ]

        axis_pair = select_peer_constellation_axis_pair(
            selected_scores=selected_scores,
            peer_scores=peer_scores,
        )

        self.assertEqual(axis_pair, ("liquidity", "debt"))


if __name__ == "__main__":
    unittest.main()
