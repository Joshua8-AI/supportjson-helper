"""Pydantic models for API request/response contracts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------
# Response schema returned by /api/parse
# --------------------------------------------------------------------------

class SupportResponse(BaseModel):
    """Structured JSON representation of a parsed customer support message."""

    original_statement: str
    parsed_intent: str
    key_details: list[str] = Field(default_factory=list)
    escalate_to_human: bool = False
    human_transfer_reason: str | None = None
    urgency: Literal["low", "medium", "high", "critical"] = "medium"
    suggested_bot_action: str = ""
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
    )


# --------------------------------------------------------------------------
# Request schemas
# --------------------------------------------------------------------------

class ParseRequest(BaseModel):
    """POST /api/parse — free-form support message to be parsed."""

    message: str = Field(..., min_length=1, max_length=1000)


class GenerateRequest(BaseModel):
    """POST /api/generate — generate a special-purpose JSON payload.

    Modes:
        human_escalation  – JSON that triggers human agent transfer
        bot_terminator    – over-the-top ultimatum JSON (uses textarea as context)
        hilarious         – funny/absurd support ticket JSON
        call_me           – request a phone callback (uses phone number as context)
    """

    mode: Literal["human_escalation", "bot_terminator", "hilarious", "call_me"]
    context: str | None = Field(None, max_length=1000)


# --------------------------------------------------------------------------
# Health check
# --------------------------------------------------------------------------

class HealthResponse(BaseModel):
    """GET /api/health — reports LLM configuration status."""

    status: str = "ok"
    llm_configured: bool = False
    provider: str = "rule-based"
    model: str = ""
