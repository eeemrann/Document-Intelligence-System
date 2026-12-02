# Document Intelligence System

Production-oriented submission for the AI Engineer document-intelligence assignment. The primary implementation is a versioned FastAPI API backed by SQLAlchemy/PostgreSQL, Alembic migrations, Redis/Celery processing, tenant-scoped persistence, typed extraction/validation contracts, and a React/TypeScript review application.

The local profile uses the same FastAPI application and processing contracts as production, with SQLite, filesystem storage, deterministic extraction, and an inline worker only as development substitutes.

## What is implemented

- PDF digital text extraction; scanned multi-page PDF OCR with page limits.
- JPG/PNG/TIFF OCR through Tesseract.
- CSV, multi-sheet XLSX, and XLS through LibreOffice conversion.
- Corrupt/mismatched upload rejection, size/type/page/sheet limits, optional ClamAV hook.
- Strict Pydantic extraction schema with null-on-ambiguity, confidence, provenance spans, provider/version, prompt version, and uncertainty.
- Deterministic local provider for offline tests and optional OpenAI structured-output provider.
- Required-field, date/currency, numeric, arithmetic, line-item, duplicate, and currency-mismatch validation.
- Tenant/user-scoped documents, findings, jobs, attempts, corrections, revisions, and audit history.
- Versioned `/api/v1` routes, RFC 7807-style errors, request IDs, structured JSON logs, CORS settings, readiness/liveness checks.
- Redis-backed Celery worker boundary with idempotency keys, retryable failures, exponential backoff, dead-letter state, and manual retry endpoint.
- PostgreSQL full-text search migration/index with a deliberately separate pluggable semantic-search boundary; no token similarity is mislabeled as semantic search.
- React + TypeScript + Vite frontend with upload progress, filters/search, detail review, provenance/confidence, findings, corrections, retry, and audit history.

## Quick local profile

Use Python 3.11 or 3.12 for the supported dependency wheels. The local profile needs Python dependencies and command-line document tools, but no secrets, Postgres, or Redis:

```bash
cp .env.example .env
python3 -m pip install -r requirements-dev.txt
python3 scripts/generate_fixtures.py
uvicorn app.main:app --app-dir backend --reload
```

Open `http://127.0.0.1:8000/api/v1/docs`. The local profile uses SQLite, local object storage, a deterministic provider, and an inline background thread. It is a dev/test convenience only.

For a reproducible environment with all PDF/OCR/conversion tools, use the Docker image with the local settings profile; the host-side Python command is not a substitute for the production containers.

Run the complete local verification path:

```bash
python3 scripts/verify_local.py
```

For a hiring-manager walkthrough of the production package without external
services, run the deterministic versioned-API showcase after installing the
development requirements:

```bash
python3 scripts/demo_production.py
```

This bounded path runs compile, pytest, Ruff, mypy, deterministic evaluation, and the frontend typecheck/build. It does not require an external LLM and reports missing optional OCR/conversion binaries rather than hiding them.

Run the production-package showcase alone with `python3 scripts/demo_production.py`; it exercises upload, the inline local job boundary, search, and an auditable typed correction using the same FastAPI routes as production.

## Production profile

Production requires PostgreSQL, Redis, JWT authentication, ClamAV (or an approved scanner adapter), Celery, and an explicit storage volume. It fails fast if those settings are missing. Copy `.env.example` to `.env`, set production secrets, then:

```bash
docker compose up --build
```

The API is at `http://localhost:8000`; the React/Nginx app is at `http://localhost:8080`. The API container runs `alembic upgrade head` before Uvicorn. The worker uses the same image and consumes Redis-backed Celery tasks.

Do not use the example password or JWT secret outside local development. See [docs/security-privacy.md](docs/security-privacy.md) and [docs/operations.md](docs/operations.md).

## API walkthrough

All production routes are under `/api/v1`. In local mode identity can be supplied with `X-Tenant-ID` and `X-User-ID`; production requires a JWT whose claims include `sub`, `tenant_id`, and an appropriate role.

```bash
# Upload one or more documents
curl -F 'files=@fixtures/sample_invoice.csv' \
  http://localhost:8000/api/v1/documents

# Search within the current tenant
curl 'http://localhost:8000/api/v1/documents?query=Acme&status=completed'

# Inspect detail, extraction, findings, jobs, and correction history
curl http://localhost:8000/api/v1/documents/DOCUMENT_ID

# Apply typed, auditable corrections
curl -X POST http://localhost:8000/api/v1/documents/DOCUMENT_ID/corrections \
  -H 'content-type: application/json' \
  -d '{"changes":{"total":181.25},"reason":"Matched signed invoice"}'

# Retry a failed/dead-letter or reviewed document
curl -X POST http://localhost:8000/api/v1/documents/DOCUMENT_ID/reprocess
```

OpenAPI is available at `/api/v1/docs`; live/readiness checks are `/api/v1/health/live` and `/api/v1/health/ready`.

## Architecture

```text
React/TypeScript + Nginx
          |
FastAPI /api/v1 + auth/CORS/problem errors/request IDs
          |
SQLAlchemy repositories -> PostgreSQL + Alembic
          |                         |
Redis broker/result store <--- Celery API/worker boundary
          |
Object storage adapter -> upload validation/scanner -> processor
          |
PDF/OCR | CSV/XLSX/XLS -> ExtractionProvider -> Pydantic schema
                                      |
                         validation findings + audit revisions
```

The database model is tenant-safe by construction: document, job, finding, and audit queries always constrain `tenant_id` from the authenticated actor. The migration creates operational indexes and a PostgreSQL GIN full-text index. Embeddings are intentionally a future provider interface rather than a fake lexical score.

## Tests and evaluation

```bash
python3 -m compileall -q backend
pytest
ruff check backend tests
mypy backend/app
cd frontend && npm run typecheck && npm run build
python3 scripts/evaluate_production.py
```

The evaluation report uses deterministic fixtures across CSV/PDF/PNG/XLSX, includes a corrupt file, measures field-level exact matches, terminal success/failure/manual-review rates, and reports runtime environment and methodology. It does not claim production accuracy from a toy fixture. See [docs/evaluation.md](docs/evaluation.md).

## Directory guide

- `backend/app/`: production API, settings, database models, services, providers, worker.
- `backend/alembic/`: migration environment and initial PostgreSQL-ready schema.
- `frontend/src/`: typed React application and API client.
- `scripts/demo_production.py`: deterministic showcase against the real versioned FastAPI package.
- `fixtures/`: deterministic labeled documents.
- `docs/`: architecture, threat model/privacy, operations, prompts, evaluation.

## Explicit limitations

- The included default provider is deterministic; OpenAI requires `EXTRACTION_PROVIDER=openai` and `OPENAI_API_KEY`. Model output is schema-validated and revalidated, never trusted directly.
- Local profile uses SQLite, inline jobs, and filesystem storage. Production profile requires Postgres/Redis/Celery/ClamAV and a durable object-storage adapter for multi-node deployments.
- PostgreSQL full-text search is implemented; semantic search requires a future embedding provider/vector index and is not overstated.
- Authentication is JWT verification, not a complete identity provider. Integrate OIDC, key rotation, RBAC policy, and tenant provisioning before production launch.
- Malware scanning, retention deletion, backups, rate limiting, metrics/tracing, and disaster recovery are documented integration points and require infrastructure ownership.
