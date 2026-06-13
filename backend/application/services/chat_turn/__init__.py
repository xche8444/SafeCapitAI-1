"""Chat Turn service package — the Market Copilot aggregation engine.

POST /api/chat/turn orchestration:
  quota -> asset/intent resolution -> parallel evidence fan-out -> conclusion (Tier 0/1).

The package is dependency-injected (see ChatTurnDeps) so it imports none of the
heavy app modules (DB, transformers, redis) and stays unit-testable in isolation.
"""

from .quota import AnonQuota
from .schemas import ChatTurnRequest
from .service import ChatTurnDeps, ChatTurnService

__all__ = ["AnonQuota", "ChatTurnRequest", "ChatTurnDeps", "ChatTurnService"]
