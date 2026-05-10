# Livro — AI-Powered Football Betting Intelligence Platform

> A production-ready quantitative football trading terminal. Detects momentum shifts, identifies odds inefficiencies, and generates AI-powered predictions in real-time.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         LIVRO PLATFORM                              │
│                                                                     │
│  ┌──────────────┐    ┌──────────────────┐    ┌───────────────────┐ │
│  │  API Sources │    │   Backend (8000) │    │ Frontend (3000)   │ │
│  │              │───▶│                  │◀──▶│                   │ │
│  │ API-Football │    │ FastAPI + Python  │    │ Next.js 15 + TS   │ │
│  │ The Odds API │    │ Momentum Engine   │    │ Recharts          │ │
│  │              │    │ Prediction Engine │    │ Zustand + TQ      │ │
│  └──────────────┘    │ AI Explanation   │    └───────────────────┘ │
│                      └────────┬─────────┘                          │
│  ┌──────────────┐             │ Pub/Sub                            │
│  │ Worker       │    ┌────────▼─────────┐                          │
│  │              │    │     Redis 7       │                          │
│  │ Ingestion    │    │ Cache + Pub/Sub   │                          │
│  │ Pipeline     │    └────────┬─────────┘                          │
│  │ (20s cycle)  │             │                                     │
│  └──────────────┘    ┌────────▼─────────┐                          │
│                      │  PostgreSQL 16    │                          │
│  ┌──────────────┐    │                  │                          │
│  │ Notifications│    │ Matches, Stats    │                          │
│  │ Telegram     │    │ Predictions       │                          │
│  │ Discord      │    │ Alerts, Momentum  │                          │
│  └──────────────┘    └──────────────────┘                          │
└─────────────────────────────────────────────────────────────────────┘
```

## Core Features

### Momentum Engine
- **Attack Intensity Score** — weighted dangerous attacks, shots on target, xG accumulation
- **Defensive Instability Score** — pressure against the defensive line, red cards, fouls
- **Pressure Persistence Score** — sustained vs. burst pressure detection
- **Momentum Velocity** — rate of change (identifies swings before bookmakers react)
- **Pattern Detection:** Fake pressure, tactical collapse, comeback patterns

### Prediction Engine (Bayesian + Poisson)
- Next goal probability within 5 and 15 minutes
- Over/Under 2.5 and 3.5 goals
- Both Teams To Score (BTTS)
- Match outcome (1X2) with live-updated Poisson models
- Comeback probability for trailing teams
- No-more-goals probability

### AI Reasoning Layer (OpenAI)
- GPT-4o-mini generates plain-English explanations citing only real data
- Throttled to once per 3 minutes per match (cost-efficient)
- Falls back to rule-based explanations when API unavailable

### Alert System
| Alert Type | Trigger |
|---|---|
| HIGH_MOMENTUM_SWING | Momentum delta > 0.7 with velocity > 0.05 |
| POSSIBLE_NEXT_GOAL | Goal probability within 5min > 65% |
| OVER_VALUE_DETECTED | Over 2.5 model prob > 68% |
| DEFENSIVE_COLLAPSE | Tactical collapse detected |
| COMEBACK_POTENTIAL | Losing team momentum > 25% comeback prob |
| FAKE_PRESSURE | High attack volume, low conversion quality |

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15, TypeScript, Tailwind CSS |
| State | Zustand (live), TanStack Query (server) |
| Charts | Recharts |
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL 16 + SQLAlchemy 2 async |
| Cache/Realtime | Redis 7 + Pub/Sub |
| WebSockets | FastAPI WebSockets |
| AI | OpenAI GPT-4o-mini |
| Data APIs | API-Football v3, The Odds API |
| Auth | JWT (python-jose) |
| Monitoring | Prometheus + structlog |
| Deployment | Docker Compose |

## Quick Start

### Prerequisites
- Docker & Docker Compose
- API keys: API-Football, The Odds API, OpenAI

### 1. Environment Setup
```bash
cp .env.example .env
# Edit .env with your API keys
```

### 2. Launch
```bash
docker compose up -d
```

### 3. Access
- **Frontend:** http://localhost:3000
- **API Docs:** http://localhost:8000/docs
- **Metrics:** http://localhost:8000/metrics

## API Keys Setup

### API-Football
1. Register at https://www.api-football.com/
2. Get your API key from the dashboard
3. Set `API_FOOTBALL_KEY=your_key` in `.env`
4. Free tier: 100 requests/day (sufficient for development)

### The Odds API
1. Register at https://the-odds-api.com/
2. Set `ODDS_API_KEY=your_key` in `.env`

### OpenAI
1. Get API key from https://platform.openai.com/
2. Set `OPENAI_API_KEY=sk-...` in `.env`
3. Uses `gpt-4o-mini` by default (~$0.15/1M tokens)

## Database Schema

Key tables: `matches`, `teams`, `leagues`, `live_stats_snapshots`, `momentum_scores`,
`predictions`, `alerts`, `match_events`, `historical_results`, `users`

Snapshots captured every 20-30 seconds per live match.

## Momentum Engine

```python
home_momentum = (
  home_attack_intensity * 0.45 +
  home_defensive_instability * 0.20 +
  home_pressure_persistence * 0.25 +
  odds_drift_signal * 0.10
)
```

## Notification Setup

### Telegram
```env
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

### Discord
```env
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

## Security
- JWT auth on all REST endpoints + WebSockets
- Rate limiting: 300 req/min per IP
- CORS via environment variable
- Redis password protected

---

*Livro is a quantitative analysis tool. Always comply with local laws regarding sports betting.*
