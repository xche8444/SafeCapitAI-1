from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from comp5703_app.services.canonical_companies import canonical_company_ids, filter_canonical_companies


def company(company_id: str, stock_code: str, name: str, country_id: str, assets: float) -> dict:
    return {
        "id": company_id,
        "stockCode": stock_code,
        "name": name,
        "countryId": country_id,
        "snapshot": {
            "assets": assets,
            "liabilities": assets * 0.5,
            "equity": assets * 0.5,
            "confidenceScore": 80,
        },
        "sparklineYears": [2023, 2024, 2025],
    }


class CanonicalCompanyTests(unittest.TestCase):
    def test_prefers_primary_listing_over_secondary_market_listing(self) -> None:
        companies = [
            company("united_states:MSFT", "MSFT", "Microsoft Corporation", "united_states", 619.0),
            company("germany:MSF.DE", "MSF.DE", "Microsoft Corporation", "germany", 619.0),
            company("italy:1MSFT.MI", "1MSFT.MI", "Microsoft Corporation", "italy", 619.0),
        ]

        self.assertEqual(canonical_company_ids(companies), {"united_states:MSFT"})
        self.assertEqual([item["stockCode"] for item in filter_canonical_companies(companies)], ["MSFT"])

    def test_override_resolves_share_class_choice(self) -> None:
        companies = [
            company("united_states:GOOG", "GOOG", "Alphabet Inc.", "united_states", 595.3),
            company("united_states:GOOGL", "GOOGL", "Alphabet Inc.", "united_states", 595.3),
            company("italy:1GOOG.MI", "1GOOG.MI", "Alphabet Inc.", "italy", 595.3),
        ]

        self.assertEqual(canonical_company_ids(companies), {"united_states:GOOGL"})

    def test_same_name_with_different_financials_is_not_merged(self) -> None:
        companies = [
            company("united_states:ABC", "ABC", "Example Holdings Inc.", "united_states", 10.0),
            company("united_kingdom:ABC.L", "ABC.L", "Example Holdings Inc.", "united_kingdom", 200.0),
        ]

        self.assertEqual(canonical_company_ids(companies), {"united_states:ABC", "united_kingdom:ABC.L"})


if __name__ == "__main__":
    unittest.main()
