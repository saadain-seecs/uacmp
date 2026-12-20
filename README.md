# UACMP — Unified AI API Cost Management Platform

One gateway for OpenAI, Gemini and DeepSeek that prices every request as it happens, attributes it to a person and team, enforces limits, and warns before the invoice does. Built for Refactr from the SRS and SDS of the NUST SEECS SE-200 project.

| Layer | Technology |
|---|---|
| Frontend | React 18, React Router, Recharts, hand-written CSS (no UI kit) |
| Backend | Python, FastAPI, SQLAlchemy 2, APScheduler |
| Database | PostgreSQL 16 (SQLite for local development and tests) |
| Quality | pytest (30 tests), Postman collection, Docker Compose |

## Try it in two minutes (no Docker, no API keys)

```bash
# terminal 1: API with demo data and simulated providers
cd backend
pip install -r requirements.txt
UACMP_MOCK_PROVIDERS=1 python -m uacmp.seed            # ~30,000 usage records over 60 days
UACMP_MOCK_PROVIDERS=1 uvicorn uacmp.main:app --port 8000

# terminal 2: web app
cd frontend && npm install && npm run dev               # http://localhost:5173
```

Sign in (password for all demo accounts: `Refactr#2026`):

| Account | Role | Sees |
|---|---|---|
| admin@refactr.net | Administrator | everything, administration, audit log |
| omar@refactr.net | Viewer | organisation dashboards, usage, reports (read-only) |
| daniyal@refactr.net | Member | own usage and limits, API keys, playground |

Seed prices are **samples**. Set the real ones under *Providers and prices*.

## Run with Docker (PostgreSQL, nginx, nightly backups)

```bash
cp deploy/.env.example deploy/.env      # set DB_PASSWORD, JWT_SECRET, MASTER_KEY
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up --build
# open http://localhost:8080 ; then seed demo data if you want it:
docker compose -f deploy/docker-compose.yml exec api python -m uacmp.seed
```

For a first real login without the demo data, create the organisation and an administrator:
`docker compose ... exec api python -m uacmp.seed` creates the demo organisation; replace its users in the UI, or adapt `uacmp/seed.py`.

## Calling the gateway

```bash
curl http://localhost:8000/v1/gateway/chat \
  -H "Authorization: Bearer uacmp_…" -H "Content-Type: application/json" \
  -d '{"provider":"openai","model":"gpt-4o-mini","messages":[{"role":"user","content":"Hello"}],"project_tag":"demo"}'
```

The reply carries the answer, token counts and the cost. Add `"stream": true` for server-sent events; the last event holds usage and cost, then `[DONE]`. Errors use `{"error":{"code","message","request_id"}}` with codes such as `spending_limit_reached` (402), `credit_exhausted` (402), `model_disabled` (403), `rate_limit_exceeded` (429), `provider_error` (502). Interactive API docs: `/api/docs`.

## What is implemented (mapped to the SDS)

- **M1 Auth**: Argon2id passwords, 8-hour JWT, lockout after 5 failures (15 min), single-use reset links, roles re-read on every request.
- **M2 Gateway**: key check, model and plan authorisation, per-user rate limit, limit check, provider call (async, streaming), usage parsing with a token-estimate fallback, recorded in one transaction. Refusals are recorded with cost 0.
- **M3 Cost engine**: exact decimal cost `(in × in price + out × out price) / unit`, price versioning by effective date, soft limits (overshoot at most one request), plan allowance plus expiring credits, admin-triggered recalculation.
- **M4 People**: users, teams, plans, per-user model exceptions.
- **M5 Dashboards and reports**: summary, by provider/model/person/team, time series, month projection against the budget, CSV and PDF exports, scheduled monthly email.
- **M6 Alerts and audit**: threshold alerts once per period (database-enforced), unusual-spend detection, append-only audit log (also guarded by a PostgreSQL trigger).
- **Reliability**: usage writes retry, then spool to disk and replay every minute, so billable usage is not lost when the database blips.
- **Security**: provider keys encrypted with AES-256-GCM, gateway keys stored as SHA-256 hashes and shown once, prompts and answers are never stored.

## Configuration

| Variable | Purpose |
|---|---|
| `UACMP_DATABASE_URL` | SQLAlchemy URL (default `sqlite:///./uacmp.db`) |
| `UACMP_JWT_SECRET` | signing secret, 32+ characters |
| `UACMP_MASTER_KEY` | base64 of 32 random bytes, encrypts provider keys. **Set before storing real keys.** |
| `UACMP_MOCK_PROVIDERS` | `1` answers with simulated replies, for demos and tests |
| `UACMP_SMTP_HOST/USER/PASSWORD/FROM` | email for alerts, resets and reports (optional) |
| `UACMP_ALLOWED_ORIGIN`, `UACMP_PUBLIC_URL` | CORS and links in emails |
| `UACMP_SCHEDULER` | `0` disables background jobs |

## Tests

```bash
cd backend && pytest -q                                           # SQLite
UACMP_DATABASE_URL=postgresql+psycopg://user:pw@host/db pytest -q # PostgreSQL
```

Import `deploy/UACMP.postman_collection.json` for a request-level walkthrough.

## Known limits and next steps

- The schema is created on start-up. Add Alembic migrations before the first production upgrade.
- Provider request formats follow their public docs at the time of writing; verify against live accounts before launch (the mock mode proves everything else).
- Rate limiting is in memory, so run one API process (as the SDS decides); move it to Redis to scale out.
- Default currency is USD; the SDS sample used PKR. Change `Organization.currency` and prices if you bill in PKR.
- Prompts are never stored, so cost anomalies cannot be traced to prompt content by design.
