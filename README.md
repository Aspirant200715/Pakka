# Pakka · Baat se bharosa

A multilingual trust layer for everyday verbal transactions. Capture a spoken repair quote in an Indian
language, read it back in each party's language, let customer and technician confirm the same frozen
version, then compare the final bill with what was agreed, with source evidence.

> **Status:** hackathon build in progress (Sarvam Year-End Hackathon, Dec 2026). Work is tracked in
> [issues](https://github.com/Aspirant200715/Pakka/issues). Nothing below is claimed as deployed until tested live.

## Stack

| Layer | Tech |
|---|---|
| Frontend | React + TypeScript + Vite + Tailwind, React Router (Vercel) |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg, Alembic (Render) |
| Data | PostgreSQL 16 |
| AI | Sarvam only: Saaras v4, Sarvam 105B, Mayura, Bulbul v4, Document AI, Prism |

## Local setup

```bash
# 1. Postgres (set PAKKA_DB_PORT if 5432 is taken, e.g. 54329)
docker compose up -d db

# 2. Backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env        # then fill real values; never commit .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (separate terminal)
cd frontend
npm ci
npm run dev
```

Health checks: `GET /health/live` (process) and `GET /health/ready` (config present and database reachable;
returns 503 with the names of missing settings, never their values).

## Tests

```bash
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://pakka:pakka@localhost:5432/pakka_test pytest -q
cd frontend && npm run lint && npm run build
```

Tests run against real PostgreSQL, never SQLite.

## Layout

```
backend/   FastAPI app (app/), Alembic migrations, tests/{unit,integration}
frontend/  Vite React app (src/{pages,components,api,types,features})
docs/      architecture, demo script, evaluation
```
