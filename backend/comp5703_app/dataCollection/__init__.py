"""Compatibility shim for the root-level dataCollection package."""

from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DATA_COLLECTION_DIR = _PROJECT_ROOT / "dataCollection"

# Make imports like app.dataCollection.services... resolve to the existing
# root-level dataCollection package without moving the module tree.
__path__ = [str(_DATA_COLLECTION_DIR)]

__all__ = ["DataCollectionService"]


def __getattr__(name: str):
    if name == "DataCollectionService":
        from comp5703_app.dataCollection.dataCollectionService import DataCollectionService

        return DataCollectionService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
