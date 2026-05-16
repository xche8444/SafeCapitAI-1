from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .service import MessageIntelligenceService

__all__ = ["MessageIntelligenceService"]


def __getattr__(name: str):
    if name == "MessageIntelligenceService":
        from .service import MessageIntelligenceService

        return MessageIntelligenceService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
