# InsightHR

[Đọc hướng dẫn bằng tiếng Việt](README.vi.md)

InsightHR is an AI-assisted continuous employee performance management system built with **Next.js 16**, **FastAPI**, and **PostgreSQL 16**. It supports the complete performance lifecycle: KPI goal alignment, work & evidence submission, verified KPI measurements, two-way 1-1 check-ins, anonymized 360-degree feedback, source-cited AI coaching, and deterministic final settlement.

## Quick Start

1. Start **Docker Desktop**.
2. From the repository root (`hrm-ai`), create `.env` if missing, build and start all services, then seed the unified **Showcase** dataset (12 accounts across 3 departments, 3 continuous cycles: CLOSED Q3, ACTIVE Q4, DRAFT Q1, internal posts/chat, and a sample AI coaching thread):

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose --env-file .env up -d --build --wait
docker compose --env-file .env exec api python -m app.cli.seed_showcase --reset
```

3. Open **http://localhost:3000** (or **http://localhost:3000/login**).

> Omit `--reset` if you only want to seed a completely empty development database without wiping existing dev data (`seed_showcase` is strictly disabled when `APP_ENV=production`). With `DEMO_MODE=true`, you can also reset the Showcase dataset directly from the top bar.

## Key Features & Demo Experience

- **1-Click Demo Switching & 5-Step Guided Walkthrough** (dev-only when `DEMO_MODE=true`): Switch instantly between HR, Managers, Employees, and Admin from the top bar, or follow the built-in 5-step interactive walkthrough drawer.
- **Continuous Performance Workflow**: 5-step visual workflow stepper on the Dashboard, milestone builder in `PlanEditor`, automatic cycle schedule presets, deadline extension requests, and consensual goal amendments.
- **AI Hub & Grounded Coaching (`/ai-reports`)**: Unified hub for contextual AI coaching (work/plan/check-in/HR coordination) and saved advisory reports. Supports both live **Google Gemini** (`AI_MODE=gemini`) and an offline **Grounded Demo AI** (`AI_MODE=demo_mock`) that cites real DB source aliases without inventing scores.
- **Enterprise Guardrails**: Strict RBAC, optimistic locking, idempotent writes, immutable calculation/measurement snapshots, and 360° feedback group-size anonymity (<3 suppression).

## Architecture & Docs

- [Architecture](docs/architecture.md) · [Database](docs/database.md) · [API Reference](docs/api.md) · [Deployment](docs/deployment.md)
- Historical per-phase logs and isolated test compose stacks are archived under `docs/archive/` and `infrastructure/docker/archive/`.
