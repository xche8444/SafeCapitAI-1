"""Daily Government module refresh entry point.

Runs the Group 3 government news pipeline and writes the snapshot consumed by
/api/government endpoints. This does not publish into Message Intelligence.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import government_news_pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parent / "government" / "latest_government_data.json"
BUNDLED_SNAPSHOT_PATH = PROJECT_ROOT / "backend" / "_lib" / "mock_government_data.json"


def _country_code(row: dict[str, Any]) -> str:
    return str(row.get("country_code") or row.get("code") or "").strip().upper()


def _snapshot_counts(result: dict[str, Any]) -> tuple[int, int]:
    countries = ((result.get("countries") or {}).get("countries") or [])
    details = result.get("country_details") or {}
    return len(countries), len(details)


def _sentiment_label(score: float) -> str:
    if score > 0.05:
        return "positive"
    if score < -0.05:
        return "negative"
    return "neutral"


def _load_json(path: Path) -> dict[str, Any]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"Could not read base government snapshot {path}: {exc}", file=sys.stderr)
    return {}


def _load_base_snapshot(output_path: Path) -> dict[str, Any]:
    # Prefer the previous daily snapshot so refreshes are cumulative, then fall back
    # to the bundled Group 3 baseline shipped with the backend image/repo.
    for candidate in (output_path, BUNDLED_SNAPSHOT_PATH):
        data = _load_json(candidate)
        if data:
            return data
    return {}


def _merge_snapshots(base: dict[str, Any], refreshed: dict[str, Any], analyzed_at: str) -> dict[str, Any]:
    merged = dict(base or {})

    detail_map = {
        str(code or "").upper(): detail
        for code, detail in ((base or {}).get("country_details") or {}).items()
        if str(code or "").strip()
    }
    detail_map.update({
        str(code or "").upper(): detail
        for code, detail in ((refreshed or {}).get("country_details") or {}).items()
        if str(code or "").strip()
    })

    country_rows: dict[str, dict[str, Any]] = {}
    for payload in ((base or {}).get("countries") or {}, (refreshed or {}).get("countries") or {}):
        for row in payload.get("countries") or []:
            if isinstance(row, dict):
                code = _country_code(row)
                if code:
                    country_rows[code] = dict(row)

    countries = [country_rows[code] for code in sorted(country_rows)]
    scores = []
    for row in countries:
        try:
            scores.append(float(row.get("overall_score") or 0.0))
        except (TypeError, ValueError):
            scores.append(0.0)
    global_score = round(sum(scores) / len(scores), 4) if scores else 0.0

    merged["countries"] = {
        "success": True,
        "count": len(countries),
        "countries": countries,
    }
    merged["country_details"] = detail_map
    merged["global_sentiment"] = {
        "success": True,
        "global_score": global_score,
        "global_label": _sentiment_label(global_score),
        "countries_count": len(countries),
        "analyzed_at": analyzed_at,
    }
    return merged


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def main() -> int:
    output_path = Path(os.getenv("GOVERNMENT_NEWS_OUTPUT_JSON") or DEFAULT_OUTPUT_PATH)
    min_countries = int(os.getenv("GOVERNMENT_NEWS_MIN_COUNTRIES", "1"))

    refreshed = government_news_pipeline.run_pipeline()
    refreshed_country_count, refreshed_detail_count = _snapshot_counts(refreshed)
    if refreshed_country_count < min_countries:
        raise RuntimeError(
            f"Government refresh produced only {refreshed_country_count} countries; "
            f"minimum required is {min_countries}. Keeping previous snapshot."
        )

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    base = _load_base_snapshot(output_path)
    result = _merge_snapshots(base, refreshed, generated_at)
    merged_country_count, merged_detail_count = _snapshot_counts(result)
    result["daily_refresh"] = {
        "success": True,
        "generated_at": generated_at,
        "output_path": str(output_path),
        "refreshed_countries_count": refreshed_country_count,
        "refreshed_country_details_count": refreshed_detail_count,
        "countries_count": merged_country_count,
        "country_details_count": merged_detail_count,
        "message_intelligence_sync": False,
    }
    _write_json_atomic(output_path, result)
    print(
        "Saved daily government snapshot: "
        f"{output_path.resolve()} ({merged_country_count} countries, "
        f"{merged_detail_count} country detail sets; refreshed {refreshed_country_count})"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Government daily refresh failed: {exc}", file=sys.stderr)
        raise
