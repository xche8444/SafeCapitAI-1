"""Pydantic request models for POST /api/chat/turn.

The response is assembled as a plain dict by ChatTurnService (kept schema-light on
purpose so evidence adapters can pass through upstream payload subsets without a
brittle model for every card type). The response contract is documented in
service.py::ChatTurnService.run_turn.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AssetRef(BaseModel):
    symbol: str
    market: str = "stock"
    name: Optional[str] = None


class ConversationItem(BaseModel):
    role: str
    content: Optional[str] = None
    # Assistant turns send back a compact summary instead of the full card payload.
    summary: Optional[str] = None
    asset: Optional[AssetRef] = None


class TurnContext(BaseModel):
    active_asset: Optional[AssetRef] = None
    # Set when the user taps a disambiguation choice; wins over text re-parsing.
    selected_choice: Optional[AssetRef] = None
    locale: str = "en"


class ChatTurnRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation: List[ConversationItem] = Field(default_factory=list, max_length=16)
    context: TurnContext = Field(default_factory=TurnContext)

    def compact_history(self) -> List[Dict[str, Any]]:
        """Rolling window used by asset carry-over; last 8 turns."""
        items = []
        for item in self.conversation[-8:]:
            items.append(
                {
                    "role": item.role,
                    "content": item.content or item.summary or "",
                    "asset": item.asset.model_dump() if item.asset else None,
                }
            )
        return items
