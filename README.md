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
- **AI Hub, Digital Tech & Grounded Coaching (`/ai-reports`)**: Unified hub for contextual AI coaching, **KPI Ingestion** (`/api/v1/ingestion/*` — HMAC-SHA256 GitHub webhooks, CSV/XLSX batch upload with Z-score `|z| > 2.5` outlier detection, 1-click simulate sync), **ML KPI Risk Prediction** (`GET /api/v1/intelligence/risk`, `GET /api/v1/intelligence/ml/metrics` using `StandardScaler + LogisticRegression`, 6 `CONTINUOUS` features, Top 3 Vietnamese explanations, Stratified 80/20 Confusion Matrix), and **RBAC-Filtered RAG** (`POST /api/v1/intelligence/rag/{reindex,query}` on `pgvector` `Vector(384)` HNSW with SQL `WHERE` filtering before `<=>` and `<3` feedback suppression). Supports `AI_MODE=demo_mock` / `gemini` and `EMBEDDING_MODE=local_fastembed` / `test_hash` / `gemini`.
- **Enterprise Guardrails**: Strict RBAC, optimistic locking, idempotent writes, immutable calculation/measurement snapshots, and 360° feedback group-size anonymity (<3 suppression).

## Architecture, Testing & Docs

- **[Architecture, Digital Tech & 5-Layer Testing Overview (Vietnamese)](docs/architecture-overview.vi.md)**
- [Architecture](docs/architecture.md) · [Database](docs/database.md) · [API Reference](docs/api.md) · [Deployment](docs/deployment.md)
- Historical per-phase logs and isolated test compose stacks are archived under `docs/archive/` and `infrastructure/docker/archive/`.

### 5-Layer Verification Commands

```powershell
# Layer 1 & 2: Backend Static, Unit & pgvector Integration (>= 90% combined coverage)
cd apps/api
.venv\Scripts\ruff.exe check app tests ..\..\tests\api
.venv\Scripts\mypy.exe app
$env:EMBEDDING_MODE="test_hash"; $env:AI_MODE="demo_mock"
.venv\Scripts\pytest.exe app/modules tests/unit -m "not integration" --cov=app --cov-report= --junitxml=../../test-reports/unit/backend-unit.xml
.venv\Scripts\pytest.exe app/modules tests/integration -m "integration" --cov=app --cov-append --cov-report=term-missing --cov-fail-under=90 --junitxml=../../test-reports/integration/backend-integration.xml

# Layer 3: API Contract (OpenAPI, ApiError, 4-role RBAC, CSRF/HMAC)
.venv\Scripts\pytest.exe ..\..\tests\api --junitxml=../../test-reports/api/api-contract.xml

# Layer 1 (Web): Typecheck, Lint & Vitest Coverage (>= 90% Statements & Lines)
cd ..\web
npm.cmd run typecheck; npm.cmd run lint; npm.cmd test -- --run --coverage

# Layer 4 & 5: Playwright E2E (5/5 specs) & k6 Performance (smoke-load p95 < 500ms)
cd ..\..\tests\e2e; npx.cmd playwright test
cd ..\..; k6 run tests/performance/smoke-load.js --summary-export=test-reports/performance/k6-summary.json
```
