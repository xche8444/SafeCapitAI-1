"""Data Collection Module - data collection module."""

__all__ = ["DataCollectionService"]


def __getattr__(name: str):
    # Lazy import keeps lightweight workflows (for example CSV-to-DB import)
    # from requiring optional fetch dependencies such as yfinance.
    if name == "DataCollectionService":
        from comp5703_dataCollection.dataCollectionService import DataCollectionService

        return DataCollectionService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
