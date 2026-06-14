from __future__ import annotations

import math
from typing import Any, Iterable, Literal, Mapping

from comp5703_app.m5.similar_company_service import generate_similar_company_ids
from comp5703_app.repositories import db_repository as repository

ProviderName = Literal["auto", "openai", "local"]

CONSTELLATION_AXES: tuple[str, ...] = ("liquidity", "debt", "refinancing")
CONSTELLATION_AXIS_PAIR_ORDER: tuple[tuple[str, str], ...] = (
    ("liquidity", "debt"),
    ("liquidity", "refinancing"),
    ("debt", "refinancing"),
)
MIN_CONSTELLATION_PEERS = 3

AXIS_DEFINITIONS: dict[str, dict[str, Any]] = {
    "liquidity": {
        "id": "liquidity",
        "label": "Liquidity",
        "description": "Liquidity score",
        "min": 0,
        "max": 100,
    },
    "debt": {
        "id": "debt",
        "label": "Debt",
        "description": "Debt score",
        "min": 0,
        "max": 100,
    },
    "refinancing": {
        "id": "refinancing",
        "label": "Refinancing",
        "description": "Refinancing score",
        "min": 0,
        "max": 100,
    },
}


def get_peer_risk_constellation(
    *,
    company_id: str,
    limit: int = 10,
    provider: ProviderName = "auto",
) -> dict[str, Any] | None:
    selected_lookup = repository.get_company_category_score_snapshots(company_ids=[company_id])
    if company_id not in selected_lookup:
        return None

    similar_company_ids = generate_similar_company_ids(company_id, n=limit, provider=provider)
    candidate_count = len(similar_company_ids)

    score_lookup = repository.get_company_category_score_snapshots(
        company_ids=[company_id, *similar_company_ids]
    )
    selected_snapshot = score_lookup.get(company_id) or selected_lookup[company_id]
    selected_scores = _category_scores(selected_snapshot)

    if _valid_score_count(selected_scores) < 2:
        return _not_renderable(company_id=company_id, candidate_count=candidate_count)

    peer_snapshots = _known_unique_peer_snapshots(
        similar_company_ids,
        score_lookup=score_lookup,
        selected_company_id=company_id,
    )
    axis_pair = select_peer_constellation_axis_pair(
        selected_scores=selected_scores,
        peer_scores=(_category_scores(peer) for peer in peer_snapshots),
    )
    if axis_pair is None:
        return _not_renderable(company_id=company_id, candidate_count=candidate_count)

    preserved_peers = [
        peer
        for peer in peer_snapshots
        if _has_pair_scores(_category_scores(peer), axis_pair)
    ]
    if len(preserved_peers) < MIN_CONSTELLATION_PEERS:
        return _not_renderable(company_id=company_id, candidate_count=candidate_count)

    x_axis, y_axis = axis_pair
    # Preserve stored category-score orientation; the frontend owns any visual labeling or inversion.
    peers = [_company_point(peer, x_axis=x_axis, y_axis=y_axis) for peer in preserved_peers]
    return {
        "companyId": company_id,
        "renderable": True,
        "reason": None,
        "candidateCount": candidate_count,
        "preservedPeerCount": len(peers),
        "omittedPeerCount": max(candidate_count - len(peers), 0),
        "axisPair": {
            "x": AXIS_DEFINITIONS[x_axis],
            "y": AXIS_DEFINITIONS[y_axis],
        },
        "selected": _company_point(selected_snapshot, x_axis=x_axis, y_axis=y_axis),
        "peers": peers,
    }


def select_peer_constellation_axis_pair(
    *,
    selected_scores: Mapping[str, Any],
    peer_scores: Iterable[Mapping[str, Any]],
) -> tuple[str, str] | None:
    peer_score_list = list(peer_scores)
    best_pair: tuple[str, str] | None = None
    best_count = -1

    for axis_pair in CONSTELLATION_AXIS_PAIR_ORDER:
        if not _has_pair_scores(selected_scores, axis_pair):
            continue
        preserved_count = sum(
            1 for scores in peer_score_list if _has_pair_scores(scores, axis_pair)
        )
        if preserved_count > best_count:
            best_pair = axis_pair
            best_count = preserved_count

    return best_pair


def _not_renderable(*, company_id: str, candidate_count: int) -> dict[str, Any]:
    return {
        "companyId": company_id,
        "renderable": False,
        "reason": "insufficient_peer_scores",
        "candidateCount": candidate_count,
        "preservedPeerCount": 0,
        "omittedPeerCount": candidate_count,
        "axisPair": None,
        "selected": None,
        "peers": [],
    }


def _known_unique_peer_snapshots(
    company_ids: Iterable[str],
    *,
    score_lookup: Mapping[str, Mapping[str, Any]],
    selected_company_id: str,
) -> list[Mapping[str, Any]]:
    seen = {selected_company_id}
    peers: list[Mapping[str, Any]] = []
    for company_id in company_ids:
        if company_id in seen:
            continue
        seen.add(company_id)
        snapshot = score_lookup.get(company_id)
        if snapshot is not None:
            peers.append(snapshot)
    return peers


def _category_scores(snapshot: Mapping[str, Any]) -> dict[str, float | None]:
    raw_scores = snapshot.get("categoryScores")
    scores = raw_scores if isinstance(raw_scores, Mapping) else {}
    return {
        axis: _finite_score(scores.get(axis))
        for axis in CONSTELLATION_AXES
    }


def _company_point(
    snapshot: Mapping[str, Any],
    *,
    x_axis: str,
    y_axis: str,
) -> dict[str, Any]:
    scores = _category_scores(snapshot)
    x = scores[x_axis]
    y = scores[y_axis]
    if x is None or y is None:
        raise ValueError("Constellation point requires numeric x and y scores.")
    return {
        "companyId": str(snapshot.get("companyId") or ""),
        "ticker": str(snapshot.get("ticker") or ""),
        "name": str(snapshot.get("name") or snapshot.get("ticker") or ""),
        "x": x,
        "y": y,
        "categoryScores": scores,
    }


def _valid_score_count(scores: Mapping[str, Any]) -> int:
    return sum(1 for axis in CONSTELLATION_AXES if _finite_score(scores.get(axis)) is not None)


def _has_pair_scores(scores: Mapping[str, Any], axis_pair: tuple[str, str]) -> bool:
    return all(_finite_score(scores.get(axis)) is not None for axis in axis_pair)


def _finite_score(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return score if math.isfinite(score) else None
