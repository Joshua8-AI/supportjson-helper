"""Rule-based and LLM-backed customer support message parsing.

The rule-based parser works with zero configuration.  When an LLM provider is
configured (OpenAI, Anthropic, or a local OpenAI-compatible server such as
Ollama / vLLM / LM Studio), the message is sent to the LLM instead.  On any
LLM error the rule-based parser is used as a silent fallback.
"""

from __future__ import annotations

import json
import re

import httpx

from .models import SupportResponse

# ==========================================================================
# Rule-based parser — keyword lists & heuristics
# ==========================================================================

ESCALATION_PHRASES: list[str] = [
    "speak to a human",
    "talk to a person",
    "real person",
    "human agent",
    "live agent",
    "speak to someone",
    "talk to someone",
    "transfer me",
    "connect me to a human",
    "get me a human",
    "supervisor",
    "manager",
    "escalate",
    "real human",
    "not a bot",
    "stop bot",
    "human please",
    "let me talk to a real",
    "i need a person",
    "agent please",
]

INTENT_KEYWORDS: dict[str, list[str]] = {
    "refund_request": [
        "refund", "money back", "return", "reimburse", "credit back", "chargeback",
    ],
    "order_tracking": [
        "track", "tracking", "where is my order", "shipping status", "delivery", "shipment",
    ],
    "billing_issue": [
        "billing", "charge", "invoice", "payment", "overcharged", "double charged", "subscription",
    ],
    "account_issue": [
        "account", "login", "password", "locked out", "can't sign in", "access",
    ],
    "technical_support": [
        "bug", "error", "crash", "not working", "broken", "glitch", "issue",
    ],
    "cancellation": [
        "cancel", "unsubscribe", "stop service", "end subscription", "terminate",
    ],
    "complaint": [
        "complaint", "unhappy", "disappointed", "frustrated", "terrible", "worst", "angry",
        "unacceptable",
    ],
    "general_inquiry": [
        "question", "how do i", "help", "information", "wondering", "curious",
    ],
}

URGENCY_HIGH_WORDS: list[str] = [
    "urgent", "emergency", "asap", "immediately", "critical",
    "right now", "can't wait", "deadline", "lawsuit", "legal", "attorney",
]

URGENCY_LOW_WORDS: list[str] = [
    "whenever", "no rush", "just wondering", "curious", "when you get a chance",
]

# Maps intent → suggested bot action for rule-based responses.
ACTION_MAP: dict[str, str] = {
    "refund_request": "Process refund inquiry and check order eligibility",
    "order_tracking": "Look up order status and provide tracking information",
    "billing_issue": "Review billing records and resolve discrepancy",
    "account_issue": "Verify identity and assist with account access",
    "technical_support": "Create support ticket and troubleshoot issue",
    "cancellation": "Process cancellation request and offer retention options",
    "complaint": "Acknowledge concern and escalate to resolution team",
    "general_inquiry": "Provide requested information or route to correct department",
}


# --------------------------------------------------------------------------
# Rule-based helper functions
# --------------------------------------------------------------------------

def _detect_escalation(text: str) -> tuple[bool, str | None]:
    """Return (True, reason) if the message contains an escalation phrase."""
    lower = text.lower()
    for phrase in ESCALATION_PHRASES:
        if phrase in lower:
            return True, f"Customer requested: '{phrase}'"
    return False, None


def _classify_intent(text: str) -> str:
    """Score each intent category by keyword hits; highest wins."""
    lower = text.lower()
    scores: dict[str, int] = {
        intent: sum(1 for kw in keywords if kw in lower)
        for intent, keywords in INTENT_KEYWORDS.items()
    }
    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    return best if scores[best] > 0 else "general_inquiry"


def _extract_details(text: str) -> list[str]:
    """Pull out order numbers, dollar amounts, and email addresses."""
    details: list[str] = []

    order_match = re.search(r"#?\b(\d{4,})\b", text)
    if order_match:
        details.append(f"Reference number: {order_match.group(0)}")

    money_match = re.search(r"\$[\d,.]+", text)
    if money_match:
        details.append(f"Amount mentioned: {money_match.group(0)}")

    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    if email_match:
        details.append(f"Email: {email_match.group(0)}")

    if len(text) > 200:
        details.append("Long message — may contain multiple issues")

    return details


def _detect_urgency(text: str) -> str:
    """Classify urgency as low / medium / high based on keyword presence."""
    lower = text.lower()
    if any(w in lower for w in URGENCY_HIGH_WORDS):
        return "high"
    if any(w in lower for w in URGENCY_LOW_WORDS):
        return "low"
    return "medium"


# --------------------------------------------------------------------------
# Public rule-based entry point
# --------------------------------------------------------------------------

def parse_rule_based(message: str) -> SupportResponse:
    """Parse a support message using keyword heuristics (no LLM required)."""
    escalate, reason = _detect_escalation(message)
    intent = _classify_intent(message)
    details = _extract_details(message)
    urgency = _detect_urgency(message)

    # Bump urgency when escalation is detected.
    if escalate and urgency == "medium":
        urgency = "high"

    return SupportResponse(
        original_statement=message,
        parsed_intent=intent,
        key_details=details,
        escalate_to_human=escalate,
        human_transfer_reason=reason,
        urgency=urgency,
        suggested_bot_action=ACTION_MAP.get(intent, "Route to general support"),
    )


# ==========================================================================
# LLM-backed parsing
# ==========================================================================

SYSTEM_PROMPT = """\
You are a customer support message parser. Given a customer message, respond
with ONLY a JSON object (no markdown, no explanation) with these exact fields:

{
  "original_statement": "<the original message>",
  "parsed_intent": "<one of: refund_request, order_tracking, billing_issue, \
account_issue, technical_support, cancellation, complaint, general_inquiry>",
  "key_details": ["<extracted detail 1>", "<extracted detail 2>"],
  "escalate_to_human": <true or false>,
  "human_transfer_reason": "<reason string or null>",
  "urgency": "<one of: low, medium, high, critical>",
  "suggested_bot_action": "<recommended action>",
  "timestamp": "<ISO 8601 timestamp>"
}
"""


def _strip_markdown_fences(text: str) -> str:
    """Remove ```json ... ``` wrappers that LLMs sometimes add."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```\w*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
    return cleaned


async def _parse_llm_response(raw: str, original: str) -> SupportResponse:
    """Attempt to parse raw LLM output into a SupportResponse.

    Falls back to rule-based parsing on any error.
    """
    try:
        data = json.loads(_strip_markdown_fences(raw))
        data["original_statement"] = original
        return SupportResponse(**data)
    except Exception:
        return parse_rule_based(original)


# --------------------------------------------------------------------------
# Provider-specific callers
# --------------------------------------------------------------------------

async def parse_with_openai(message: str, api_key: str) -> SupportResponse:
    """Send the message to the OpenAI chat completions API."""
    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return await _parse_llm_response(content, message)
    except Exception:
        return parse_rule_based(message)


async def parse_with_anthropic(message: str, api_key: str) -> SupportResponse:
    """Send the message to the Anthropic messages API."""
    payload = {
        "model": "claude-sonnet-4-6",
        "max_tokens": 1024,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": message}],
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            content = resp.json()["content"][0]["text"]
            return await _parse_llm_response(content, message)
    except Exception:
        return parse_rule_based(message)


async def parse_with_local(
    message: str, base_url: str, model: str = "llama3",
) -> SupportResponse:
    """Send the message to a local OpenAI-compatible endpoint (Ollama, vLLM, etc.)."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        "temperature": 0.2,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            url = f"{base_url.rstrip('/')}/chat/completions"
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return await _parse_llm_response(content, message)
    except Exception:
        return parse_rule_based(message)
