from __future__ import annotations

from typing import Optional

from ..m4_analysis.artifact_store import M4ArtifactStore

_artifact_store = M4ArtifactStore()


def persist_m4_artifact(*, company: str, fiscal_year: int, country: Optional[str] = None) -> dict:
    return _artifact_store.persist_artifact(company=company, fiscal_year=fiscal_year, country=country)
