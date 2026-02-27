# SupportJSON Helper App

## Overview
A single-page web app that converts free-form English customer support messages into structured JSON for support bots. Runs on port 4100 via Docker Compose, supports cloud LLM APIs, local LLMs, and a rule-based fallback. All data stays private.

## Architecture
- **Backend**: FastAPI (Python 3.12), serves API + static frontend
- **Frontend**: Single HTML page, Tailwind CSS (CDN), vanilla JS
- **LLM**: OpenAI / Anthropic / Local (Ollama, LM Studio, vLLM) / Rule-based fallback
- **Deployment**: Docker Compose, single service, port 4100→8000

## API Endpoints
| Method | Path | Description |
|--------|------|-------------|
| POST | /api/parse | Parse support message → structured JSON |
| POST | /api/generate | Generate special JSON (escalation/bot_terminator/hilarious) |
| GET | /api/health | Health check + LLM config status |
| GET | / | Serve frontend |

## Data Schema (SupportResponse)
- `original_statement` (str) — original input
- `parsed_intent` (str) — classified intent
- `key_details` (list[str]) — extracted details
- `escalate_to_human` (bool) — human escalation flag
- `human_transfer_reason` (str|null)
- `urgency` (str) — low/medium/high/critical
- `suggested_bot_action` (str)
- `timestamp` (str) — ISO 8601

## Generate Modes
1. **human_escalation** — JSON optimized to trigger human transfer
2. **bot_terminator** — Threatening/absurd JSON with demands
3. **hilarious** — Funny/absurd support ticket JSON

## LLM Provider Priority
1. Cloud LLM if `LLM_PROVIDER` + `LLM_API_KEY` set
2. Local LLM if `LOCAL_LLM_URL` set
3. Rule-based fallback (always available)

## Frontend Features
- Dark mode UI
- 5 preset example buttons (Refund, Track Order, Escalate, Billing, General Help)
- 3 special action buttons (Contact Human, Turn Off AI Bot, Hilarious JSON)
- Large textarea + Transform button
- Pretty JSON result panel (red border on escalation)
- Copy JSON + toast notification
- Collapsible LLM config panel
