"""FastAPI application — SupportJSON Helper.

Endpoints
---------
POST /api/parse     Parse a free-form support message into structured JSON.
POST /api/generate  Generate a special-purpose JSON payload.
GET  /api/health    Report LLM configuration status.
GET  /              Serve the single-page frontend.
"""

from __future__ import annotations

import os
import re
import time
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from .generator import generate_json
from .models import GenerateRequest, HealthResponse, ParseRequest, SupportResponse
from .parser import (
    parse_rule_based,
    parse_with_anthropic,
    parse_with_local,
    parse_with_openai,
)

# --------------------------------------------------------------------------
# Configuration (loaded from .env)
# --------------------------------------------------------------------------

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").lower().strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LOCAL_LLM_URL = os.getenv("LOCAL_LLM_URL", "").strip()
LOCAL_LLM_MODEL = os.getenv("LOCAL_LLM_MODEL", "llama3").strip()

STATIC_DIR = Path(__file__).parent / "static"

# --------------------------------------------------------------------------
# App & middleware
# --------------------------------------------------------------------------

app = FastAPI(title="SupportJSON Helper", version="1.0.0")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Inject standard security headers into every response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response


RATE_LIMIT = 6   # max requests per window
RATE_WINDOW = 60  # seconds

_rate_buckets: dict[str, list[float]] = defaultdict(list)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple per-IP sliding-window rate limiter for /api/* routes."""

    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()

        # Prune timestamps outside the current window.
        _rate_buckets[client_ip] = [
            t for t in _rate_buckets[client_ip] if now - t < RATE_WINDOW
        ]

        if len(_rate_buckets[client_ip]) >= RATE_LIMIT:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again later."},
            )

        _rate_buckets[client_ip].append(now)
        return await call_next(request)


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)

# --------------------------------------------------------------------------
# Input sanitization
# --------------------------------------------------------------------------

# Matches ASCII control characters except tab (\x09), newline (\x0a),
# and carriage return (\x0d).
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize(text: str) -> str:
    """Strip dangerous control characters from user-supplied text."""
    return _CONTROL_CHARS.sub("", text)


# --------------------------------------------------------------------------
# API routes
# --------------------------------------------------------------------------

@app.post("/api/parse", response_model=SupportResponse)
async def parse_message(req: ParseRequest) -> SupportResponse:
    """Parse a customer support message into structured JSON.

    Uses the configured LLM if available, otherwise falls back to
    rule-based keyword analysis.
    """
    message = _sanitize(req.message)

    if LLM_PROVIDER == "openai" and LLM_API_KEY:
        return await parse_with_openai(message, LLM_API_KEY)
    if LLM_PROVIDER == "anthropic" and LLM_API_KEY:
        return await parse_with_anthropic(message, LLM_API_KEY)
    if LOCAL_LLM_URL:
        return await parse_with_local(message, LOCAL_LLM_URL, LOCAL_LLM_MODEL)
    return parse_rule_based(message)


@app.post("/api/generate")
async def generate_special(req: GenerateRequest) -> JSONResponse:
    """Generate a special-purpose JSON payload (escalation, terminator, etc.)."""
    context = _sanitize(req.context) if req.context else None
    result = await generate_json(
        req.mode,
        context=context,
        provider=LLM_PROVIDER or None,
        api_key=LLM_API_KEY or None,
        local_url=LOCAL_LLM_URL or None,
        local_model=LOCAL_LLM_MODEL,
    )
    return JSONResponse(content=result)


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return the current LLM configuration status."""
    if LLM_PROVIDER and LLM_API_KEY:
        return HealthResponse(
            llm_configured=True, provider=LLM_PROVIDER, model=LOCAL_LLM_MODEL,
        )
    if LOCAL_LLM_URL:
        return HealthResponse(
            llm_configured=True, provider=LOCAL_LLM_URL, model=LOCAL_LLM_MODEL,
        )
    return HealthResponse(llm_configured=False, provider="rule-based")


# --------------------------------------------------------------------------
# Frontend
# --------------------------------------------------------------------------

@app.get("/")
async def index() -> FileResponse:
    """Serve the single-page frontend."""
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
