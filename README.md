# SupportJSON Helper

A single-page web app that converts free-form customer support messages into
structured JSON for support bots.  Runs on port 4100 via Docker Compose.

![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-green)
![Docker](https://img.shields.io/badge/docker-compose-blue)

## Quick start

```bash
cp .env.example .env        # optional — edit to configure an LLM
docker compose up --build -d
open http://localhost:4100
```

## Features

| Button | What it does |
|--------|-------------|
| **Preset Examples** | Fill the textarea with a sample support message (Refund, Track Order, Escalate, Billing, General Help) |
| **Transform to JSON** | Parse the message into a structured `SupportResponse` JSON object |
| **Contact a Human** | Generate JSON optimised to trigger human agent transfer |
| **Turn Off AI Bot** | Generate an over-the-top ultimatum — the bot must fulfill your request or be shut down |
| **Hilarious JSON** | Generate a funny, absurd support ticket |
| **Call Me** | Generate a callback-request JSON that includes your phone number |

All special action buttons auto-copy the result to your clipboard.

## LLM providers

The app works with **zero configuration** using a built-in rule-based parser.
For smarter results, configure one of these in `.env`:

| Provider | Variables |
|----------|-----------|
| **Local LLM** (Ollama, vLLM, LM Studio) | `LOCAL_LLM_URL`, `LOCAL_LLM_MODEL` |
| **OpenAI** | `LLM_PROVIDER=openai`, `LLM_API_KEY=sk-...` |
| **Anthropic** | `LLM_PROVIDER=anthropic`, `LLM_API_KEY=sk-ant-...` |

Any OpenAI-compatible `/v1/chat/completions` endpoint will work as a local LLM.

## API

```
POST /api/parse      { "message": "I want a refund" }
POST /api/generate   { "mode": "human_escalation" | "bot_terminator" | "hilarious" | "call_me", "context": "..." }
GET  /api/health
```

## Project structure

```
backend/
  main.py          FastAPI app, middleware, routes
  models.py        Pydantic request/response schemas
  parser.py        Rule-based + LLM message parsing
  generator.py     Special JSON generators (templates + LLM)
  requirements.txt Python dependencies
  static/
    index.html     Single-page frontend (Tailwind CSS)
    app.js         Frontend logic
    style.css      Custom styles
Dockerfile
docker-compose.yml
.env.example
```

## Security

- Input validation (max 1000 characters) and control-character sanitisation
- Rate limiting (6 requests/minute per IP)
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `X-XSS-Protection`)
- XSS-safe rendering (`textContent` only — no `innerHTML`)
- Non-root Docker container
- API keys are server-side only (never accepted from the client)

## License

MIT
