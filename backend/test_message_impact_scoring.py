from datetime import datetime, timedelta, timezone

from application.services.messages.assets import normalize_asset_query
from application.services.messages import calibration as calibration_module
from application.services.messages.calibration import CalibrationSnapshot, fit_and_store_calibration
from application.services.messages.price_response import PriceResponseLabel, PriceResponseService
from application.services.messages.scoring import FinBERTScorer, compute_raw_impact, compute_relevance, score_source_credibility


def test_relevance_formula_penalizes_incidental_mentions():
    asset = normalize_asset_query("AAPL", asset_type="stock")

    incidental = compute_relevance(
        asset,
        title="Morning roundup on streaming and podcasts",
        body="A presenter mentioned Apple Podcasts in passing while covering media trends.",
        summary="Podcast distribution update.",
    )
    focused = compute_relevance(
        asset,
        title="Apple stock rises after stronger iPhone demand",
        body="Apple shares gained after the iPhone maker beat revenue expectations and raised guidance.",
        summary="Apple earnings and iPhone demand drove the move.",
    )

    assert incidental.relevance < focused.relevance
    assert focused.title_component > 0
    assert focused.mention_density_component > 0


def test_raw_impact_formula_produces_bullish_classification():
    result = compute_raw_impact(
        relevance=0.92,
        signed_sentiment=0.88,
        event_strength=0.75,
        event_direction=1,
        freshness=0.95,
        source_credibility=0.9,
    )

    assert result.impact_magnitude_raw is not None
    assert result.signed_impact_raw is not None
    assert result.signed_impact_raw > 12
    assert result.classification_raw == "bullish"


def test_calibration_snapshot_gracefully_falls_back_when_history_missing():
    snapshot = CalibrationSnapshot(
        scope_type="symbol",
        asset_type="stock",
        canonical_asset="AAPL",
        model_version="test",
        sample_count=8,
        status="insufficient_history",
        magnitude_x=[],
        magnitude_y=[],
        confidence_x=[],
        confidence_y=[],
    )

    applied = snapshot.apply(14.5)

    assert applied["signed_impact_calibrated"] is None
    assert applied["classification_calibrated"] is None
    assert applied["calibration_status"] == "insufficient_history"


def test_calibration_snapshot_predicts_expected_next_day_move_from_beta():
    snapshot = CalibrationSnapshot(
        scope_type="symbol",
        asset_type="stock",
        canonical_asset="AAPL",
        model_version="test",
        sample_count=24,
        status="complete",
        beta=0.08,
        intercept=0.15,
        input_mean=2.0,
        input_sxx=80.0,
        target_mean=0.31,
        residual_std=1.2,
        r2=0.42,
        direction_accuracy=0.66,
    )

    applied = snapshot.apply(10.0)

    assert applied["expected_next_day_move_24h"] == 0.95
    assert applied["signed_impact_calibrated"] == 0.95
    assert applied["prediction_reliability"] == 0.528
    assert applied["predicted_move_interval_low_24h"] < applied["expected_next_day_move_24h"]
    assert applied["predicted_move_interval_high_24h"] > applied["expected_next_day_move_24h"]
    assert applied["prediction_interval_confidence_level"] == 0.8
    assert applied["regression_beta"] == 0.08
    assert applied["regression_sample_count"] == 24


def test_calibration_snapshot_uses_mean_input_when_article_score_missing():
    snapshot = CalibrationSnapshot(
        scope_type="symbol",
        asset_type="stock",
        canonical_asset="AAPL",
        model_version="test",
        sample_count=24,
        status="complete",
        beta=0.10,
        intercept=0.20,
        input_mean=3.0,
        target_mean=0.50,
        r2=0.50,
        direction_accuracy=0.70,
    )

    applied = snapshot.apply(None)

    assert applied["expected_next_day_move_24h"] == 0.5


def test_finbert_predict_falls_back_to_heuristic_when_model_unavailable(monkeypatch):
    scorer = FinBERTScorer()
    monkeypatch.setattr(scorer, "_ensure_loaded", lambda: False)

    result = scorer.predict(["Tesla shares rally after earnings beat expectations"])[0]

    assert result.backend == "heuristic"
    assert result.signed_sentiment is not None


def test_msft_known_asset_expands_to_microsoft_context():
    asset = normalize_asset_query("MSFT", asset_type="stock")

    assert asset.display_name == "Microsoft"
    assert "microsoft" in asset.aliases
    assert "azure" in asset.context_terms


def test_generic_stock_short_name_alias_improves_relevance_matching():
    asset = normalize_asset_query("PLTR", asset_type="stock", display_name="Palantir Technologies Inc.")

    relevance = compute_relevance(
        asset,
        title="Palantir shares rise after new government contract",
        body="Palantir stock gained after analysts highlighted stronger contract momentum.",
        summary="Palantir won a new contract.",
    )

    assert relevance.relevance > 0.0
    assert "palantir" in relevance.matched_aliases


def test_source_credibility_includes_phase_three_and_four_publishers():
    assert score_source_credibility("https://www.federalreserve.gov/feeds/press_monetary.xml") == 0.98
    assert score_source_credibility("https://www.coindesk.com/markets/2026/03/31/sample-story/") == 0.86
    assert score_source_credibility("https://finance.yahoo.com/news/sample-story.html") == 0.84


def test_price_label_marks_old_missing_future_window_as_unavailable():
    service = PriceResponseService()
    event_time = datetime.now(timezone.utc) - timedelta(days=3)
    series = [
        (event_time + timedelta(hours=1), 100.0),
        (event_time + timedelta(hours=6), 101.0),
    ]

    label = service._label_from_series(
        series,
        event_time,
        timing_confidence="high",
        market_session="continuous_market",
        sample_source="test",
    )

    assert label.label_status == "unavailable"
    assert label.ret_24h is None


def test_stock_price_label_uses_next_trading_day_close_for_after_hours_news():
    service = PriceResponseService()
    asset = normalize_asset_query("NVDA", asset_type="stock")
    event_time = datetime(2026, 3, 30, 21, 15, tzinfo=timezone.utc)  # 17:15 ET, after-hours
    series = [
        (datetime(2026, 3, 31, 14, 0, tzinfo=timezone.utc), 100.0),
        (datetime(2026, 3, 31, 20, 0, tzinfo=timezone.utc), 102.0),
        (datetime(2026, 4, 1, 20, 0, tzinfo=timezone.utc), 105.0),
    ]

    label = service._label_series_for_asset(
        asset,
        series,
        event_time,
        timing_confidence="high",
        market_session="after_hours",
        sample_source="test",
    )

    assert label.label_status == "complete"
    assert label.horizon_label == "next_trading_day_close"
    assert label.sample_source == "test:next_trading_day_close"
    assert label.market_timestamp == datetime(2026, 3, 31, 14, 0, tzinfo=timezone.utc)
    assert label.target_timestamp == datetime(2026, 4, 1, 20, 0, tzinfo=timezone.utc)
    assert label.ret_24h == 0.05


def test_stock_price_response_falls_back_to_polygon_when_db_label_unavailable(monkeypatch):
    service = PriceResponseService()
    asset = normalize_asset_query("NVDA", asset_type="stock")
    event_time = datetime.now(timezone.utc) - timedelta(days=3)
    db_label = PriceResponseLabel(
        market_timestamp=event_time,
        timing_confidence="high",
        market_session="in_market",
        start_price=100.0,
        end_price_24h=None,
        ret_24h=None,
        abs_ret_24h=None,
        dir_24h=None,
        label_status="unavailable",
        sample_source="db:stock_market_data",
    )
    polygon_label = PriceResponseLabel(
        market_timestamp=event_time,
        timing_confidence="high",
        market_session="in_market",
        start_price=100.0,
        end_price_24h=103.0,
        ret_24h=0.03,
        abs_ret_24h=0.03,
        dir_24h=1,
        label_status="complete",
        sample_source="polygon",
    )

    monkeypatch.setattr(service, "_compute_database_response", lambda *_args, **_kwargs: db_label)
    monkeypatch.setattr(service, "_compute_polygon_response", lambda *_args, **_kwargs: polygon_label)

    label = service.compute_24h_response(asset, event_time)

    assert label.label_status == "complete"
    assert label.sample_source == "polygon"


def test_futures_price_response_uses_market_data_adapter_series():
    event_time = datetime(2026, 3, 30, 10, 0, tzinfo=timezone.utc)
    asset = normalize_asset_query("GOLD", asset_type="futures")

    class FakeMarketDataService:
        async def get_price_response_series(self, **_kwargs):
            return {
                "success": True,
                "provider": "twelvedata",
                "data": [
                    {"timestamp": int((event_time + timedelta(hours=1)).timestamp() * 1000), "close": 100.0},
                    {"timestamp": int((event_time + timedelta(hours=25)).timestamp() * 1000), "close": 104.0},
                ],
            }

    service = PriceResponseService(market_data_service=FakeMarketDataService())

    label = service.compute_24h_response(asset, event_time)

    assert label.label_status == "complete"
    assert label.sample_source == "twelvedata"
    assert label.ret_24h == 0.04


def test_calibration_uses_symbol_specific_rows_before_fallback(monkeypatch):
    symbol_rows = [{"signed_impact_raw": float(index + 1), "ret_24h": 0.01 * (index + 1), "direction_hit": 1} for index in range(12)]
    asset_rows = [{"signed_impact_raw": float(index + 3), "ret_24h": 0.005 * (index + 1), "direction_hit": 1} for index in range(20)]
    pooled_rows = [{"signed_impact_raw": float(index + 5), "ret_24h": 0.004 * (index + 1), "direction_hit": 1} for index in range(30)]

    def fake_load_rows(asset_type=None, canonical_asset=None):
        if canonical_asset == "AAPL":
            return symbol_rows
        if asset_type == "stock":
            return asset_rows
        return pooled_rows

    monkeypatch.setattr(calibration_module, "_load_calibration_rows", fake_load_rows)
    monkeypatch.setattr(calibration_module, "_store_snapshot", lambda snapshot, metadata=None: None)

    snapshot = fit_and_store_calibration("stock", "AAPL")

    assert snapshot.status == "complete"
    assert snapshot.scope_type == "symbol"
    assert snapshot.canonical_asset == "AAPL"
    assert snapshot.sample_count == len(symbol_rows)


def test_calibration_uses_pooled_fallback_when_symbol_and_asset_history_are_sparse(monkeypatch):
    asset_rows = [{"signed_impact_raw": 10.0, "ret_24h": 0.01, "direction_hit": 1}] * 4
    pooled_rows = [{"signed_impact_raw": float(index + 5), "ret_24h": 0.005 * (index + 1), "direction_hit": 1} for index in range(20)]

    def fake_load_rows(asset_type=None, canonical_asset=None):
        if canonical_asset == "AAPL":
            return asset_rows
        return asset_rows if asset_type == "stock" else pooled_rows

    monkeypatch.setattr(calibration_module, "_load_calibration_rows", fake_load_rows)
    monkeypatch.setattr(calibration_module, "_store_snapshot", lambda snapshot, metadata=None: None)

    snapshot = fit_and_store_calibration("stock", "AAPL")

    assert snapshot.status == "complete"
    assert snapshot.scope_type == "pooled_global"
    assert snapshot.sample_count == len(pooled_rows)


def test_load_calibration_snapshot_prefers_complete_fallback_over_symbol_history_gap(monkeypatch):
    rows = [
        {
            "scope_type": "symbol",
            "asset_type": "stock",
            "canonical_asset": "NVDA",
            "model_version": "message_impact_calibration_v1",
            "sample_count": 10,
            "status": "insufficient_history",
            "calibrator_type": "linear_regression_beta",
            "magnitude_x": [],
            "magnitude_y": [],
            "confidence_x": [],
            "confidence_y": [],
            "metadata": {},
            "updated_at": datetime.now(timezone.utc),
        },
        {
            "scope_type": "asset_type",
            "asset_type": "stock",
            "canonical_asset": "",
            "model_version": "message_impact_calibration_v1",
            "sample_count": 43,
            "status": "complete",
            "calibrator_type": "linear_regression_beta",
            "magnitude_x": [],
            "magnitude_y": [],
            "confidence_x": [],
            "confidence_y": [],
            "metadata": {
                "beta": -0.05543,
                "intercept": 0.102,
                "input_mean": -1.1,
                "target_mean": 0.21,
                "r2": 0.34,
                "direction_accuracy": 0.69,
            },
            "updated_at": datetime.now(timezone.utc),
        },
    ]

    class DummyCursor:
        def execute(self, *_args, **_kwargs):
            return None

        def fetchone(self):
            ordered = sorted(
                rows,
                key=lambda row: (
                    {"complete": 0, "pending": 1, "insufficient_history": 2, "unavailable": 3}.get(row["status"], 9),
                    {"symbol": 0, "asset_type": 1, "pooled_global": 2}.get(row["scope_type"], 9),
                ),
            )
            return ordered[0]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(calibration_module, "ensure_message_impact_schema", lambda: None)
    monkeypatch.setattr(calibration_module, "get_cursor", lambda cursor_factory=None: DummyCursor())

    snapshot = calibration_module.load_calibration_snapshot("stock", "NVDA")

    assert snapshot is not None
    assert snapshot.status == "complete"
    assert snapshot.scope_type == "asset_type"
    assert snapshot.sample_count == 43
