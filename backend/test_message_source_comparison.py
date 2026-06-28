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


class SourceComparisonTests(unittest.TestCase):
    def test_detects_cross_source_sentiment_disagreement(self):
        result = compare_source_sentiment(
            [
                _record("government", 0.12),
                _record("news", 0.10),
                _record("social", -0.20),
            ]
        )

        self.assertTrue(result["disagreement"]["direction_conflict"])
        self.assertIn(result["disagreement"]["level"], {"medium", "high"})
        self.assertEqual(result["review_signal"], "cross-source sentiment disagreement")

    def test_consensus_uses_configurable_source_weights(self):
        records = [
            _record("government", 0.30),
            _record("news", 0.10),
            _record("social", -0.30),
        ]

        default_result = compare_source_sentiment(records)
        social_heavy_result = compare_source_sentiment(
            records,
            source_weights={"government": 0.10, "news": 0.10, "social": 0.80},
        )

        self.assertNotEqual(
            default_result["consensus"]["sentiment_score"],
            social_heavy_result["consensus"]["sentiment_score"],
        )
        self.assertLess(
            social_heavy_result["consensus"]["sentiment_score"],
            default_result["consensus"]["sentiment_score"],
        )

    def test_category_weighting_uses_relevance_confidence_credibility(self):
        result = compare_source_sentiment(
            [
                _record(
                    "news",
                    0.80,
                    relevance_score=1.0,
                    sentiment_confidence=1.0,
                    source_credibility=1.0,
                ),
                _record(
                    "news",
                    -0.80,
                    relevance_score=0.1,
                    sentiment_confidence=0.1,
                    source_credibility=0.1,
                ),
            ]
        )

        self.assertGreater(result["source_categories"]["news"]["average_sentiment"], 0.5)

    def test_partial_coverage_adds_limitation(self):
        result = compare_source_sentiment([_record("news", 0.12)])

        self.assertEqual(result["disagreement"]["level"], "unknown")
        self.assertEqual(result["review_signal"], "partial source coverage")
        self.assertTrue(
            any("partial source coverage" in limitation for limitation in result["limitations"])
        )

    def test_accepts_sentiment_score_alias(self):
        result = compare_source_sentiment(
            [
                _record("news", None, signed_sentiment=None, sentiment_score=0.24),
                _record("social", None, signed_sentiment=None, sentiment_score=0.10),
            ]
        )

        self.assertEqual(result["source_categories"]["news"]["average_sentiment"], 0.24)
        self.assertEqual(result["consensus"]["sentiment_label"], "positive")

    def test_filters_unscored_review_items(self):
        result = compare_source_sentiment(
            [
                _record("news", 0.20),
                {
                    "signed_sentiment": -1.0,
                    "sentiment_score": -1.0,
                    "canonical_asset": "TSLA",
                    "asset_type": "stock",
                },
                {
                    "message_module": "social",
                    "signed_sentiment": None,
                    "sentiment_score": None,
                    "canonical_asset": "TSLA",
                    "asset_type": "stock",
                },
            ]
        )

        self.assertEqual(result["source_categories"]["news"]["record_count"], 1)
        self.assertEqual(result["source_categories"]["social"]["record_count"], 0)
        self.assertEqual(result["consensus"]["sentiment_score"], 0.2)

    def test_accepts_relevance_alias(self):
        result = compare_source_sentiment(
            [
                _record("news", 0.70, relevance_score=None, relevance=1.0),
                _record("news", -0.70, relevance_score=None, relevance=0.1),
            ]
        )

        self.assertGreater(result["source_categories"]["news"]["average_sentiment"], 0.4)

    def test_output_avoids_risk_terms(self):
        result = compare_source_sentiment(
            [
                _record("government", 0.12),
                _record("news", 0.10),
                _record("social", -0.20),
            ]
        )
        banned_terms = [
            "buy",
            "sell",
            "hold",
            "confirmed manipulation",
            "fraud",
            "illegal activity",
            "proof of manipulation",
            "risk_score",
            "manipulation_score",
            "MIRS",
            "market_integrity_risk",
        ]

        def walk(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield str(key)
                    yield from walk(item)
            elif isinstance(value, list):
                for item in value:
                    yield from walk(item)
            elif isinstance(value, str):
                yield value

        output_text = "\n".join(walk(result)).lower()
        for term in banned_terms:
            self.assertNotIn(term.lower(), output_text)


if __name__ == "__main__":
    unittest.main()
