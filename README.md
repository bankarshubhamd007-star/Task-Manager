# Task Manager REST API

Production-ready Task Management REST API built with **Python 3.12**, **`uv`**, **FastAPI**, **Pydantic v2**, **SQLAlchemy 2.0**, and **PostgreSQL (`psycopg` v3)**.

Supports creating tasks with a required title, listing/filtering/searching/sorting/paginating tasks, partial updates with a strict lifecycle state machine (`todo`, `in_progress`, `on_hold`, `done`), optimistic concurrency locking (`version`), hard deletion by UUID, normalized JSON errors, structured logging with `X-Request-ID` correlation, and **96.15%** automated test coverage against real PostgreSQL.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Runtime & Packaging** | Python 3.12, `uv` (`pyproject.toml` + `uv.lock`) |
| **API Framework** | FastAPI + Uvicorn |
| **Validation & Config** | Pydantic v2 + `pydantic-settings` |
| **Persistence** | SQLAlchemy 2.0 + PostgreSQL (`psycopg[binary]`) |
| **Testing** | `pytest`, `httpx` (`TestClient`), `pytest-cov` |
| **Code Quality** | Ruff (lint + format), `mypy` (`strict = true`) |
| **Observability** | Structured JSON logging + `X-Request-ID` middleware |

---

## Architecture

Layered architecture separating HTTP concerns, business rules, and PostgreSQL persistence behind a storage-agnostic `TaskRepository` `Protocol`:

```text
HTTP Client
  └─> RequestContextMiddleware (X-Request-ID, JSON Content-Type guard, security headers, access logs)
        └─> Global Exception Handlers (normalized error envelope, 400/422/500 hygiene)
              └─> FastAPI Routers (/health, /api/v1/tasks) + Pydantic v2 Schemas
                    └─> TaskService (defaults, state machine, optimistic locking, no-op handling)
                          └─> TaskRepository Protocol
                                └─> SQLAlchemyTaskRepository (PostgreSQL + psycopg v3)
```

---

## Project Structure

```text
Task-Manager/
├── pyproject.toml
├── uv.lock
├── .python-version
├── .env.example
├── README.md
├── src/task_manager/
│   ├── main.py                      # App factory (create_app), lifespan, Uvicorn entrypoint
│   ├── core/                        # config, logging, errors, middleware
│   ├── db/                          # SQLAlchemy Base, PostgreSQL pooling, session dependency
│   ├── domain/                      # TaskStatus enum + ALLOWED_TRANSITIONS state machine
│   ├── models/                      # SQLAlchemy 2.0 Task ORM model (UUID, TIMESTAMPTZ, CHECK)
│   ├── repositories/                # TaskRepository Protocol + SQLAlchemyTaskRepository
│   ├── schemas/                     # Pydantic v2 request/response/error schemas
│   ├── services/                    # TaskService business logic orchestration
│   └── api/                         # DI wiring + v1 /health and /api/v1/tasks routers
└── tests/                           # 73 automated tests against real PostgreSQL (taskdb_test)
```

---

## Quick Start (Local Development)

### 1. Prerequisites
- Python **3.12+**
- **`uv`** package manager
- **PostgreSQL 16+** running locally with two databases created:
  - `taskdb` (development/app database)
  - `taskdb_test` (isolated database for automated tests)

```sql
CREATE DATABASE taskdb;
CREATE DATABASE taskdb_test;
```

### 2. Install Dependencies
```powershell
uv sync
```

### 3. Configure Environment
Copy `.env.example` to `.env` and fill in your PostgreSQL credentials (URL-encode special characters in passwords, e.g., `@` → `%40`):

```powershell
Copy-Item .env.example .env
```

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/taskdb
TEST_DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/taskdb_test
```

### 4. Run the API Server
Tables are created automatically on startup via the FastAPI lifespan hook:

```powershell
uv run uvicorn task_manager.main:app --reload
```

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `http://127.0.0.1:8000/health`

---

## API Reference

| Method | Path | Purpose | Success | Error Codes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Liveness & PostgreSQL `SELECT 1` probe | `200 OK` | `503` |
| `POST` | `/api/v1/tasks` | Create task (`status` defaults to `todo`) | `201 Created` + `Location` | `400`, `415`, `422` |
| `GET` | `/api/v1/tasks` | List tasks (`status`, `q`, `sort_by`, `order`, `limit`, `offset`) | `200 OK` | `422` |
| `GET` | `/api/v1/tasks/{task_id}` | Fetch single task by UUID | `200 OK` | `404`, `422` |
| `PATCH` | `/api/v1/tasks/{task_id}` | Partial update (`title`, `description`, `status`, optional `version`) | `200 OK` | `400`, `404`, `409`, `415`, `422` |
| `DELETE` | `/api/v1/tasks/{task_id}` | Delete task by UUID | `204 No Content` | `404`, `422` |

### Status State Machine

| Current | Allowed Next | Rejected (`409 Conflict`) |
| :--- | :--- | :--- |
| `todo` | `in_progress`, `on_hold`, `done` | — |
| `in_progress` | `todo`, `on_hold`, `done` | — |
| `on_hold` | `todo`, `in_progress` | `done` *(resume before finishing)* |
| `done` | `in_progress` *(reopen)* | `todo`, `on_hold` |

Same-status updates with no other changes are idempotent no-ops (`200 OK`, no DB write or version bump).

### Example `curl` Workflow

```bash
# Create
curl -i -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Ship production API", "description": "Verify PostgreSQL"}'

# List & filter
curl "http://127.0.0.1:8000/api/v1/tasks?status=todo&q=Ship&sort_by=created_at&order=desc&limit=20&offset=0"

# Update status with optimistic concurrency version check
curl -X PATCH http://127.0.0.1:8000/api/v1/tasks/<task_id> \
  -H "Content-Type: application/json" \
  -d '{"status": "on_hold", "version": 1}'

# Delete (204 empty body; repeating returns 404)
curl -i -X DELETE http://127.0.0.1:8000/api/v1/tasks/<task_id>
```

---

## Quality Gates

All checks run via `uv`:

```powershell
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
uv run pytest --cov=task_manager --cov-report=term-missing --cov-fail-under=95
```

Latest verified results:
- **Ruff lint & format:** All checks passed (36 files formatted)
- **`mypy --strict`:** Zero issues in 36 source files
- **`pytest`:** **73 passed in 5.33s** — **96.15%** total coverage (against PostgreSQL `taskdb_test`)

---

## Production Roadmap (Deliberately Out of Scope for v1)

- **Schema migrations:** Alembic versioned migrations replacing `Base.metadata.create_all()`
- **Auth & multi-tenancy:** OAuth2/JWT + per-user `owner_id` scoping
- **Scale:** Cursor-based pagination for large datasets, Redis rate limiting, PgBouncer pooling
- **Data lifecycle:** Soft deletes (`deleted_at`) for audit recovery
- **Operations:** Multi-stage non-root `Dockerfile`, GitHub Actions CI, OpenTelemetry metrics/tracing
