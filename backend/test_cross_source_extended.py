"""
Extended backend tests for Cross-Source Sentiment Comparison.
Covers boundary conditions, edge cases, and edge behavior not covered by the existing tests.
"""
import unittest
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from application.services.messages.source_comparison import compare_source_sentiment


def _record(module, sentiment, **overrides):
    record = {
        "message_module": module,
        "signed_sentiment": sentiment,
        "sentiment_confidence": 0.8,
        "relevance_score": 0.8,
        "source_credibility": 0.8,
        "canonical_asset": "TSLA",
        "asset_type": "stock",
        "source": "Example",
        "domain": "example.com",
        "module_metadata": {},
    }
    record.update(overrides)
    return record


class CrossSourceExtendedTests(unittest.TestCase):
    """Supplementary boundary & edge-case tests for source_comparison.py."""

    # ── Empty / null input ───────────────────────────────────
    def test_empty_records_returns_full_structure(self):
        result = compare_source_sentiment([])
        self.assertEqual(result["schema_version"], "source_comparison.v1")
        self.assertIn("source_categories", result)
        self.assertIn("consensus", result)
        self.assertIsNone(result["consensus"]["sentiment_score"])

    def test_none_input_treated_as_empty(self):
        result = compare_source_sentiment(None)
        self.assertIsNone(result["consensus"]["sentiment_score"])

    # ── Non-dict filtering ───────────────────────────────────
    def test_non_dict_records_are_filtered(self):
        result = compare_source_sentiment([
            _record("news", 0.30),
            "not a dict",
            123,
            None,
            _record("government", 0.10),
        ])
        self.assertIn("news", result["source_categories"])
        self.assertIn("government", result["source_categories"])

    # ── Unsupported message_module ───────────────────────────
    def test_unsupported_module_is_filtered(self):
        result = compare_source_sentiment([
            _record("news", 0.20),
            {"message_module": "unsupported_module", "signed_sentiment": 0.50},
        ])
        self.assertEqual(
            result["source_categories"]["news"]["record_count"], 1
        )

    def test_missing_message_module_is_filtered(self):
        # Records without message_module are filtered out (not defaulted to news)
        result = compare_source_sentiment([
            _record("news", 0.20),
            {"signed_sentiment": 0.30, "sentiment_confidence": 0.8,
             "relevance_score": 0.8, "source_credibility": 0.8},
        ])
        # Only the record with message_module="news" is counted
        self.assertEqual(
            result["source_categories"]["news"]["record_count"], 1
        )

    # ── Boundary sentiment values ────────────────────────────
    def test_sentiment_at_zero_produces_neutral(self):
        result = compare_source_sentiment([
            _record("news", 0.0),
        ])
        self.assertEqual(result["consensus"]["sentiment_label"], "neutral")
        self.assertEqual(result["consensus"]["sentiment_score"], 0.0)

    def test_sentiment_at_positive_1(self):
        result = compare_source_sentiment([
            _record("news", 1.0),
            _record("social", 1.0),
        ])
        self.assertEqual(result["consensus"]["sentiment_label"], "positive")
        self.assertAlmostEqual(result["consensus"]["sentiment_score"], 1.0)

    def test_sentiment_at_negative_1(self):
        result = compare_source_sentiment([
            _record("news", -1.0),
            _record("social", -1.0),
        ])
        self.assertEqual(result["consensus"]["sentiment_label"], "negative")
        self.assertAlmostEqual(result["consensus"]["sentiment_score"], -1.0)

    def test_sentiment_near_epsilon_boundary(self):
        result = compare_source_sentiment(
            [_record("news", 0.05), _record("social", -0.05)],
            neutral_epsilon=0.05,
        )
        self.assertIn(result["consensus"]["sentiment_label"], {"neutral", "positive"})

    # ── min_category_records ─────────────────────────────────
    def test_min_category_records_filter(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            min_category_records=2,
        )
        self.assertEqual(result["source_categories"]["news"]["coverage"], "missing")
        self.assertIsNone(result["source_categories"]["news"]["average_sentiment"])

    def test_min_category_records_floor_to_1(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            min_category_records=0,
        )
        self.assertEqual(result["source_categories"]["news"]["coverage"], "present")

    # ── Weight edge cases ────────────────────────────────────
    def test_non_numeric_weight_ignored(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            source_weights={"news": "invalid", "social": 0.5},
        )
        self.assertEqual(
            result["source_categories"]["news"]["weight"],
            0.35,  # default
        )

    def test_negative_weight_ignored(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            source_weights={"news": -1.0},
        )
        self.assertEqual(
            result["source_categories"]["news"]["weight"],
            0.35,  # default because coerced < 0
        )

    def test_nan_weight_ignored(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            source_weights={"news": float("nan")},
        )
        self.assertEqual(result["source_categories"]["news"]["weight"], 0.35)

    def test_zero_weight_accepted(self):
        result = compare_source_sentiment(
            [_record("news", 0.30)],
            source_weights={"news": 0},
        )
        self.assertEqual(result["source_categories"]["news"]["weight"], 0)

    # ── Consensus weight redistribution ──────────────────────
    def test_consensus_weights_sum_to_one(self):
        result = compare_source_sentiment([
            _record("news", 0.30),
            _record("government", 0.10),
            _record("social", -0.15),
        ])
        weights_total = sum(result["consensus"]["weights_used"].values())
        self.assertAlmostEqual(weights_total, 1.0, places=3)

    # ── Pairwise disagreement ────────────────────────────────
    def test_one_source_produces_unknown_disagreement(self):
        result = compare_source_sentiment([
            _record("news", 0.50),
        ])
        self.assertEqual(result["disagreement"]["level"], "unknown")
        self.assertEqual(result["disagreement"]["pairs"], [])

    def test_two_sources_produces_one_pair(self):
        result = compare_source_sentiment([
            _record("news", 0.50),
            _record("social", -0.30),
        ])
        self.assertEqual(len(result["disagreement"]["pairs"]), 1)

    def test_three_sources_produces_three_pairs(self):
        result = compare_source_sentiment([
            _record("news", 0.50),
            _record("government", 0.20),
            _record("social", -0.30),
        ])
        self.assertEqual(len(result["disagreement"]["pairs"]), 3)

    def test_direction_conflict_detection(self):
        result = compare_source_sentiment([
            _record("news", 0.50),
            _record("social", -0.40),
        ])
        self.assertTrue(result["disagreement"]["direction_conflict"])
        self.assertIn(result["disagreement"]["level"], {"medium", "high"})

    # ── Schema version ───────────────────────────────────────
    def test_output_includes_expected_schema_version(self):
        result = compare_source_sentiment([_record("news", 0.20)])
        self.assertEqual(result["schema_version"], "source_comparison.v1")

    # ── Confidence alias support ─────────────────────────────
    def test_confidence_field_alias_accepted(self):
        record = _record("news", 0.30, confidence=0.9)
        del record["sentiment_confidence"]
        result = compare_source_sentiment([record])
        self.assertEqual(result["source_categories"]["news"]["coverage"], "present")

    def test_relevance_field_alias_accepted(self):
        record = _record("news", 0.30, relevance=0.9)
        del record["relevance_score"]
        result = compare_source_sentiment([record])
        self.assertEqual(result["source_categories"]["news"]["coverage"], "present")


if __name__ == "__main__":
    unittest.main()
