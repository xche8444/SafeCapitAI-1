from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import math
import os
from statistics import NormalDist
from typing import Any, Optional

import numpy as np

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore

try:
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LinearRegression
except Exception:  # pragma: no cover
    SimpleImputer = None  # type: ignore
    LinearRegression = None  # type: ignore

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")

from application.services.messages.cache import CALIBRATION_MODEL_VERSION, SCORING_VERSION, ensure_message_impact_schema


logger = logging.getLogger(__name__)
MIN_CALIBRATION_SAMPLE_SIZE = max(8, int(os.getenv("MESSAGE_CALIBRATION_MIN_SAMPLES", "12")))
MIN_POOLED_CALIBRATION_SAMPLE_SIZE = max(MIN_CALIBRATION_SAMPLE_SIZE, int(os.getenv("MESSAGE_CALIBRATION_MIN_POOLED_SAMPLES", "18")))
EXPECTED_MOVE_NEUTRAL_BAND = float(os.getenv("MESSAGE_EXPECTED_MOVE_NEUTRAL_BAND", "0.30"))
EXPECTED_MOVE_CLIP = float(os.getenv("MESSAGE_EXPECTED_MOVE_CLIP", "12.0"))
PREDICTION_INTERVAL_CONFIDENCE_LEVEL = min(
    0.99,
    max(0.50, float(os.getenv("MESSAGE_PREDICTION_INTERVAL_CONFIDENCE_LEVEL", "0.80"))),
)


@dataclass(frozen=True)
class CalibrationSnapshot:
    message_module: str
    scope_type: str
    asset_type: str
    canonical_asset: str
    model_version: str
    sample_count: int
    status: str
    magnitude_x: list[float] = field(default_factory=list)
    magnitude_y: list[float] = field(default_factory=list)
    confidence_x: list[float] = field(default_factory=list)
    confidence_y: list[float] = field(default_factory=list)
    calibrator_type: str = "linear_regression_beta"
    beta: Optional[float] = None
    intercept: Optional[float] = None
    input_mean: Optional[float] = None
    target_mean: Optional[float] = None
    input_sxx: Optional[float] = None
    residual_std: Optional[float] = None
    r2: Optional[float] = None
    direction_accuracy: Optional[float] = None
    prediction_interval_confidence_level: float = PREDICTION_INTERVAL_CONFIDENCE_LEVEL
    updated_at: Optional[datetime] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def apply(self, signed_impact_raw: Optional[float]) -> dict[str, Any]:
        if self.status != "complete":
            return _empty_apply_payload(self.status)

        input_value = signed_impact_raw
        if input_value is None or (isinstance(input_value, float) and math.isnan(input_value)):
            input_value = self.input_mean

        if input_value is None or self.beta is None or self.intercept is None:
            payload = _empty_apply_payload(self.status)
            payload.update(
                {
                    "expected_next_day_move_24h": self.target_mean,
                    "regression_beta": self.beta,
                    "regression_intercept": self.intercept,
                    "regression_r2": self.r2,
                    "regression_direction_accuracy": self.direction_accuracy,
                    "regression_sample_count": self.sample_count,
                }
            )
            return payload

        predicted_move = _clip_expected_move((self.intercept or 0.0) + (self.beta or 0.0) * float(input_value))
        reliability = _blend_confidence(self.r2, self.direction_accuracy)
        interval_low, interval_high = _prediction_interval_bounds(
            predicted_move=predicted_move,
            input_value=float(input_value),
            input_mean=self.input_mean,
            input_sxx=self.input_sxx,
            residual_std=self.residual_std,
            sample_count=self.sample_count,
            confidence_level=self.prediction_interval_confidence_level,
        )
        return {
            "impact_magnitude_calibrated": round(abs(predicted_move), 4),
            "signed_impact_calibrated": round(predicted_move, 4),
            "classification_calibrated": _classify_expected_move(predicted_move),
            "calibrated_confidence": round(reliability, 4) if reliability is not None else None,
            "calibration_status": "complete",
            "expected_next_day_move_24h": round(predicted_move, 4),
            "prediction_reliability": round(reliability, 4) if reliability is not None else None,
            "predicted_move_interval_low_24h": round(interval_low, 4) if interval_low is not None else None,
            "predicted_move_interval_high_24h": round(interval_high, 4) if interval_high is not None else None,
            "prediction_interval_confidence_level": round(float(self.prediction_interval_confidence_level), 4),
            "regression_beta": round(float(self.beta), 8),
            "regression_intercept": round(float(self.intercept), 8),
            "regression_r2": round(float(self.r2), 6) if self.r2 is not None else None,
            "regression_direction_accuracy": round(float(self.direction_accuracy), 6) if self.direction_accuracy is not None else None,
            "regression_sample_count": int(self.sample_count),
        }


def _clip_expected_move(value: float) -> float:
    return max(-EXPECTED_MOVE_CLIP, min(EXPECTED_MOVE_CLIP, float(value)))


def _classify_expected_move(value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    if value >= EXPECTED_MOVE_NEUTRAL_BAND:
        return "bullish"
    if value <= -EXPECTED_MOVE_NEUTRAL_BAND:
        return "bearish"
    return "neutral"


def _blend_confidence(r2: Optional[float], direction_accuracy: Optional[float]) -> Optional[float]:
    if r2 is None and direction_accuracy is None:
        return None
    r2_value = max(0.0, min(1.0, float(r2 or 0.0)))
    direction_value = max(0.0, min(1.0, float(direction_accuracy or 0.0)))
    return (0.45 * direction_value) + (0.55 * r2_value)


def _prediction_interval_bounds(
    *,
    predicted_move: Optional[float],
    input_value: Optional[float],
    input_mean: Optional[float],
    input_sxx: Optional[float],
    residual_std: Optional[float],
    sample_count: int,
    confidence_level: float,
) -> tuple[Optional[float], Optional[float]]:
    if (
        predicted_move is None
        or input_value is None
        or residual_std is None
        or residual_std <= 0
        or sample_count <= 1
    ):
        return None, None

    safe_confidence = min(0.99, max(0.50, float(confidence_level or PREDICTION_INTERVAL_CONFIDENCE_LEVEL)))
    z_score = NormalDist().inv_cdf((1.0 + safe_confidence) / 2.0)

    leverage = 1.0 + (1.0 / max(sample_count, 1))
    if input_sxx is not None and input_sxx > 1e-9 and input_mean is not None:
        leverage += ((float(input_value) - float(input_mean)) ** 2) / float(input_sxx)

    interval_radius = z_score * float(residual_std) * math.sqrt(max(leverage, 1e-9))
    low = _clip_expected_move(float(predicted_move) - interval_radius)
    high = _clip_expected_move(float(predicted_move) + interval_radius)
    if low > high:
        low, high = high, low
    return low, high


def _empty_apply_payload(status: str) -> dict[str, Any]:
    return {
        "impact_magnitude_calibrated": None,
        "signed_impact_calibrated": None,
        "classification_calibrated": None,
        "calibrated_confidence": None,
        "calibration_status": status,
        "expected_next_day_move_24h": None,
        "prediction_reliability": None,
        "predicted_move_interval_low_24h": None,
        "predicted_move_interval_high_24h": None,
        "prediction_interval_confidence_level": round(float(PREDICTION_INTERVAL_CONFIDENCE_LEVEL), 4),
        "regression_beta": None,
        "regression_intercept": None,
        "regression_r2": None,
        "regression_direction_accuracy": None,
        "regression_sample_count": None,
    }


def _coerce_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        numeric = float(value)
    except Exception:
        return None
    if math.isnan(numeric):
        return None
    return numeric


def _row_to_snapshot(row: dict[str, Any]) -> CalibrationSnapshot:
    metadata = row.get("metadata") or {}
    return CalibrationSnapshot(
        message_module=row.get("message_module") or "news",
        scope_type=row.get("scope_type") or "asset_type",
        asset_type=row.get("asset_type") or "",
        canonical_asset=row.get("canonical_asset") or "",
        model_version=row.get("model_version") or CALIBRATION_MODEL_VERSION,
        sample_count=int(row.get("sample_count") or 0),
        status=row.get("status") or "pending",
        calibrator_type=row.get("calibrator_type") or "linear_regression_beta",
        magnitude_x=[float(value) for value in row.get("magnitude_x") or []],
        magnitude_y=[float(value) for value in row.get("magnitude_y") or []],
        confidence_x=[float(value) for value in row.get("confidence_x") or []],
        confidence_y=[float(value) for value in row.get("confidence_y") or []],
        beta=_coerce_float(metadata.get("beta")),
        intercept=_coerce_float(metadata.get("intercept")),
        input_mean=_coerce_float(metadata.get("input_mean")),
        target_mean=_coerce_float(metadata.get("target_mean")),
        input_sxx=_coerce_float(metadata.get("input_sxx")),
        residual_std=_coerce_float(metadata.get("residual_std")),
        r2=_coerce_float(metadata.get("r2")),
        direction_accuracy=_coerce_float(metadata.get("direction_accuracy")),
        prediction_interval_confidence_level=float(
            metadata.get("prediction_interval_confidence_level") or PREDICTION_INTERVAL_CONFIDENCE_LEVEL
        ),
        updated_at=row.get("updated_at"),
        metadata=metadata if isinstance(metadata, dict) else {},
    )


def load_calibration_snapshot(
    asset_type: str,
    canonical_asset: Optional[str] = None,
    *,
    message_module: str = "news",
) -> Optional[CalibrationSnapshot]:
    asset_symbol = (canonical_asset or "").upper().strip()
    try:
        ensure_message_impact_schema()
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT
                    scope_type,
                    asset_type,
                    canonical_asset,
                    model_version,
                    sample_count,
                    status,
                    calibrator_type,
                    magnitude_x,
                    magnitude_y,
                    confidence_x,
                    confidence_y,
                    metadata,
                    updated_at
                FROM analytics.message_calibration_models
                WHERE message_module = %s
                  AND model_version = %s
                  AND scoring_version = %s
                  AND (
                    (scope_type = 'symbol' AND asset_type = %s AND canonical_asset = %s)
                    OR (scope_type = 'asset_type' AND asset_type = %s AND canonical_asset = '')
                    OR (scope_type = 'pooled_global' AND asset_type = '' AND canonical_asset = '')
                  )
                ORDER BY
                    CASE status
                        WHEN 'complete' THEN 0
                        WHEN 'pending' THEN 1
                        WHEN 'insufficient_history' THEN 2
                        WHEN 'unavailable' THEN 3
                        ELSE 9
                    END ASC,
                    CASE scope_type
                        WHEN 'symbol' THEN 0
                        WHEN 'asset_type' THEN 1
                        WHEN 'pooled_global' THEN 2
                        ELSE 9
                    END ASC,
                    updated_at DESC
                LIMIT 1
                """,
                (
                    message_module,
                    CALIBRATION_MODEL_VERSION,
                    SCORING_VERSION,
                    asset_type,
                    asset_symbol,
                    asset_type,
                ),
            )
            row = cursor.fetchone()
        snapshot = _row_to_snapshot(row) if row else None
        if snapshot is not None and snapshot.status == "complete":
            return snapshot
        if message_module != "news":
            prior = load_calibration_snapshot(asset_type, asset_symbol or None, message_module="news")
            if prior is not None and prior.status == "complete":
                return _clone_prior_snapshot(
                    prior,
                    message_module=message_module,
                    asset_type=asset_type,
                    canonical_asset=asset_symbol,
                )
        return snapshot
    except Exception as exc:  # pragma: no cover
        logger.warning(
            "Unable to load calibration snapshot for %s/%s/%s: %s",
            message_module,
            asset_type,
            asset_symbol or "*",
            exc,
        )
        return None


def _clone_prior_snapshot(
    prior: CalibrationSnapshot,
    *,
    message_module: str,
    asset_type: str,
    canonical_asset: str,
) -> CalibrationSnapshot:
    metadata = {
        **(prior.metadata if isinstance(prior.metadata, dict) else {}),
        "prior_message_module": prior.message_module,
        "prior_scope_type": prior.scope_type,
        "calibration_mode": "news_prior",
    }
    return CalibrationSnapshot(
        message_module=message_module,
        scope_type=prior.scope_type,
        asset_type=asset_type,
        canonical_asset=canonical_asset,
        model_version=prior.model_version,
        sample_count=prior.sample_count,
        status="complete",
        magnitude_x=list(prior.magnitude_x),
        magnitude_y=list(prior.magnitude_y),
        confidence_x=list(prior.confidence_x),
        confidence_y=list(prior.confidence_y),
        calibrator_type=prior.calibrator_type,
        beta=prior.beta,
        intercept=prior.intercept,
        input_mean=prior.input_mean,
        target_mean=prior.target_mean,
        input_sxx=prior.input_sxx,
        residual_std=prior.residual_std,
        r2=prior.r2,
        direction_accuracy=prior.direction_accuracy,
        prediction_interval_confidence_level=prior.prediction_interval_confidence_level,
        updated_at=prior.updated_at,
        metadata=metadata,
    )


def fit_and_store_calibration(
    asset_type: str,
    canonical_asset: Optional[str] = None,
    *,
    message_module: str = "news",
) -> CalibrationSnapshot:
    symbol = (canonical_asset or "").upper().strip()
    ensure_message_impact_schema()
    if LinearRegression is None or SimpleImputer is None:
        snapshot = CalibrationSnapshot(
            message_module=message_module,
            scope_type="symbol" if symbol else "asset_type",
            asset_type=asset_type,
            canonical_asset=symbol,
            model_version=CALIBRATION_MODEL_VERSION,
            sample_count=0,
            status="unavailable",
            calibrator_type="fallback",
        )
        _store_snapshot(snapshot, metadata={"reason": "linear_regression_unavailable"})
        return snapshot

    if symbol:
        symbol_rows = _load_calibration_rows(
            asset_type=asset_type,
            canonical_asset=symbol,
            message_module=message_module,
        )
        if len(symbol_rows) >= MIN_CALIBRATION_SAMPLE_SIZE:
            snapshot = _fit_snapshot(
                asset_type,
                symbol_rows,
                scope_type="symbol",
                canonical_asset=symbol,
                message_module=message_module,
            )
            _store_snapshot(
                snapshot,
                metadata={
                    **snapshot.metadata,
                    "scope": "symbol",
                    "canonical_asset": symbol,
                    "symbol_sample_count": len(symbol_rows),
                },
            )
            return snapshot

    asset_rows = _load_calibration_rows(asset_type=asset_type, message_module=message_module)
    if len(asset_rows) >= MIN_CALIBRATION_SAMPLE_SIZE:
        snapshot = _fit_snapshot(
            asset_type,
            asset_rows,
            scope_type="asset_type",
            canonical_asset="",
            message_module=message_module,
        )
        _store_snapshot(
            snapshot,
            metadata={
                **snapshot.metadata,
                "scope": "asset_type",
                "asset_type_sample_count": len(asset_rows),
                "symbol_sample_count": len(symbol_rows) if symbol else None,
            },
        )
        return snapshot

    pooled_rows = _load_calibration_rows(message_module=message_module)
    if len(pooled_rows) >= MIN_POOLED_CALIBRATION_SAMPLE_SIZE:
        snapshot = _fit_snapshot(
            asset_type,
            pooled_rows,
            scope_type="pooled_global",
            canonical_asset="",
            message_module=message_module,
        )
        _store_snapshot(
            snapshot,
            metadata={
                **snapshot.metadata,
                "scope": "pooled_global",
                "pooled_sample_count": len(pooled_rows),
                "asset_type_sample_count": len(asset_rows),
                "symbol_sample_count": len(symbol_rows) if symbol else None,
            },
        )
        return snapshot

    snapshot = CalibrationSnapshot(
        message_module=message_module,
        scope_type="symbol" if symbol else "asset_type",
        asset_type=asset_type,
        canonical_asset=symbol,
        model_version=CALIBRATION_MODEL_VERSION,
        sample_count=len(symbol_rows) if symbol else len(asset_rows),
        status="insufficient_history",
    )
    _store_snapshot(
        snapshot,
        metadata={
            "reason": "insufficient_history",
            "scope": "symbol" if symbol else "asset_type",
            "canonical_asset": symbol,
            "symbol_sample_count": len(symbol_rows) if symbol else None,
            "asset_type_sample_count": len(asset_rows),
            "pooled_sample_count": len(pooled_rows),
        },
    )
    return snapshot


def _load_calibration_rows(
    asset_type: Optional[str] = None,
    canonical_asset: Optional[str] = None,
    *,
    message_module: str = "news",
) -> list[dict[str, Any]]:
    clauses = [
        "scores.message_module = %s",
        "responses.message_module = %s",
        "articles.message_module = %s",
        "scores.scoring_version = %s",
        "responses.label_status = 'complete'",
        "(scores.signed_impact_raw IS NOT NULL OR responses.ret_24h IS NOT NULL)",
    ]
    params: list[Any] = [message_module, message_module, message_module, SCORING_VERSION]

    if asset_type:
        clauses.append("scores.asset_type = %s")
        params.append(asset_type)
    if canonical_asset:
        clauses.append("scores.canonical_asset = %s")
        params.append(canonical_asset.upper().strip())

    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            f"""
            SELECT
                scores.signed_impact_raw,
                responses.ret_24h,
                articles.published_at,
                CASE
                    WHEN scores.signed_impact_raw IS NULL OR responses.ret_24h IS NULL THEN NULL
                    WHEN ABS(responses.ret_24h) < 0.00001 THEN 0
                    WHEN SIGN(scores.signed_impact_raw) = SIGN(responses.ret_24h) THEN 1
                    ELSE 0
                END AS direction_hit
            FROM analytics.message_asset_scores scores
            JOIN analytics.message_price_responses responses
              ON responses.article_id = scores.article_id
             AND responses.canonical_asset = scores.canonical_asset
            JOIN analytics.message_news_articles articles
              ON articles.article_id = scores.article_id
            WHERE {' AND '.join(clauses)}
            ORDER BY COALESCE(articles.published_at, articles.created_at) ASC
            """,
            tuple(params),
        )
        return cursor.fetchall() or []


def _fit_snapshot(
    asset_type: str,
    rows: list[dict[str, Any]],
    *,
    scope_type: str,
    canonical_asset: str,
    message_module: str,
) -> CalibrationSnapshot:
    x_values = np.array(
        [np.nan if row.get("signed_impact_raw") is None else float(row.get("signed_impact_raw")) for row in rows],
        dtype=float,
    ).reshape(-1, 1)
    y_values = np.array(
        [np.nan if row.get("ret_24h") is None else float(row.get("ret_24h")) * 100.0 for row in rows],
        dtype=float,
    ).reshape(-1, 1)

    x_imputer = SimpleImputer(strategy="mean")
    y_imputer = SimpleImputer(strategy="mean")
    x_filled = x_imputer.fit_transform(x_values)
    y_filled = y_imputer.fit_transform(y_values).reshape(-1)

    model = LinearRegression()
    model.fit(x_filled, y_filled)
    predictions = model.predict(x_filled)
    residuals = y_filled - predictions
    beta = float(model.coef_[0]) if np.ndim(model.coef_) else float(model.coef_)
    intercept = float(model.intercept_)
    r2 = float(model.score(x_filled, y_filled)) if len(y_filled) >= 2 else 0.0
    x_mean = float(x_imputer.statistics_[0]) if len(x_imputer.statistics_) else 0.0
    x_flat = x_filled.reshape(-1)
    input_sxx = float(np.sum((x_flat - x_mean) ** 2))
    dof = max(len(y_filled) - 2, 1)
    residual_std = float(math.sqrt(np.sum(residuals ** 2) / dof)) if len(y_filled) else 0.0

    direction_matches = []
    for predicted, actual in zip(predictions, y_filled):
        if abs(actual) < 0.0001:
            direction_matches.append(1.0 if abs(predicted) < EXPECTED_MOVE_NEUTRAL_BAND else 0.0)
        else:
            direction_matches.append(1.0 if np.sign(predicted) == np.sign(actual) else 0.0)
    direction_accuracy = float(np.mean(direction_matches)) if direction_matches else 0.0

    published_values = [row.get("published_at") for row in rows if row.get("published_at")]
    input_mean = x_mean
    target_mean = float(y_imputer.statistics_[0]) if len(y_imputer.statistics_) else 0.0
    metadata = {
        "beta": beta,
        "intercept": intercept,
        "input_mean": input_mean,
        "input_sxx": input_sxx,
        "target_mean": target_mean,
        "residual_std": residual_std,
        "r2": r2,
        "direction_accuracy": direction_accuracy,
        "prediction_interval_confidence_level": PREDICTION_INTERVAL_CONFIDENCE_LEVEL,
        "scope": scope_type,
        "canonical_asset": canonical_asset,
        "oldest_published_at": min(published_values).isoformat() if published_values else None,
        "latest_published_at": max(published_values).isoformat() if published_values else None,
    }

    return CalibrationSnapshot(
        message_module=message_module,
        scope_type=scope_type,
        asset_type=asset_type if scope_type != "pooled_global" else "",
        canonical_asset=canonical_asset if scope_type == "symbol" else "",
        model_version=CALIBRATION_MODEL_VERSION,
        sample_count=len(rows),
        status="complete",
        calibrator_type="linear_regression_beta",
        beta=beta,
        intercept=intercept,
        input_mean=input_mean,
        target_mean=target_mean,
        input_sxx=input_sxx,
        residual_std=residual_std,
        r2=r2,
        direction_accuracy=direction_accuracy,
        prediction_interval_confidence_level=PREDICTION_INTERVAL_CONFIDENCE_LEVEL,
        updated_at=datetime.now(timezone.utc),
        metadata=metadata,
    )


def _store_snapshot(snapshot: CalibrationSnapshot, metadata: Optional[dict[str, Any]] = None) -> None:
    metadata_payload = {**snapshot.metadata, **(metadata or {})}
    try:
        ensure_message_impact_schema()
        with get_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO analytics.message_calibration_models (
                    message_module,
                    scope_type,
                    asset_type,
                    canonical_asset,
                    model_version,
                    scoring_version,
                    calibrator_type,
                    sample_count,
                    status,
                    magnitude_x,
                    magnitude_y,
                    confidence_x,
                    confidence_y,
                    metadata,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, NOW())
                ON CONFLICT (message_module, scope_type, asset_type, canonical_asset, model_version, scoring_version) DO UPDATE
                SET
                    calibrator_type = EXCLUDED.calibrator_type,
                    sample_count = EXCLUDED.sample_count,
                    status = EXCLUDED.status,
                    magnitude_x = EXCLUDED.magnitude_x,
                    magnitude_y = EXCLUDED.magnitude_y,
                    confidence_x = EXCLUDED.confidence_x,
                    confidence_y = EXCLUDED.confidence_y,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW()
                """,
                (
                    snapshot.message_module,
                    snapshot.scope_type,
                    snapshot.asset_type,
                    snapshot.canonical_asset,
                    snapshot.model_version,
                    SCORING_VERSION,
                    snapshot.calibrator_type,
                    snapshot.sample_count,
                    snapshot.status,
                    json_dumps(snapshot.magnitude_x),
                    json_dumps(snapshot.magnitude_y),
                    json_dumps(snapshot.confidence_x),
                    json_dumps(snapshot.confidence_y),
                    json_dumps(metadata_payload),
                ),
            )
    except Exception as exc:  # pragma: no cover
        logger.warning(
            "Unable to store calibration snapshot for %s/%s/%s: %s",
            snapshot.scope_type,
            snapshot.asset_type,
            snapshot.canonical_asset or "*",
            exc,
        )


def json_dumps(value: Any) -> str:
    import json

    return json.dumps(value, default=str)
