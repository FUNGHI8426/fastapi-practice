# FastAPI E-Commerce & Flash-Sale Backend API (`v1.0.0`)

A production-structured RESTful backend API built with **FastAPI**, **SQLAlchemy 2.0**, **PostgreSQL**, **JWT Authentication**, and **pytest**, following a modular **Router–Service–Repository** three-tier architecture.

## Key Features

- **Three-Tier Architecture**: Strict separation of concerns across `routers/` (HTTP transport & validation), `services/` (business rules & ACID transaction boundaries), and `repositories/` (SQLAlchemy 2.0 ORM queries).
- **Authentication & Security**: Password hashing via Argon2 (`pwdlib`) and stateless OAuth2 Bearer JWT access tokens (`PyJWT`).
- **Concurrency & Inventory Integrity**: ACID transaction rollback protection preventing overselling during order creation.
- **Automated Testing & Code Quality**: Isolated SQLite test database via FastAPI `dependency_overrides`, verified by 11 end-to-end `pytest` integration tests and linted/formatted with `Ruff`.

## Tech Stack

- **Framework**: Python 3.12+, FastAPI, Pydantic v2 (`pydantic-settings`)
- **Database & ORM**: PostgreSQL, SQLAlchemy 2.0 (`Mapped` / `mapped_column`), `psycopg`
- **Auth & Security**: `PyJWT`, `pwdlib[argon2]`
- **Testing & Linting**: `pytest`, `httpx`, `ruff`

## Project Structure

```text
week2_fastapi/
├── app/
│   ├── core/
│   │   ├── deps.py          # OAuth2 & current user dependency injection
│   │   └── security.py      # Argon2 password hashing & JWT token creation
│   ├── repositories/        # Pure database CRUD operations
│   ├── routers/             # API endpoints (auth, products, orders)
│   ├── services/            # Business logic & transaction commit/rollback
│   ├── config.py            # Environment configuration via pydantic-settings
│   ├── database.py          # SQLAlchemy engine & session lifecycle
│   ├── main.py              # FastAPI application entrypoint
│   ├── models.py            # ORM database models (User, Product, Order)
│   └── schemas.py           # Pydantic request/response schemas
├── tests/
│   ├── conftest.py          # Test database fixtures & dependency overrides
│   └── test_api.py          # 11 integration tests covering auth, products & orders
├── .env.example             # Environment variable template
├── pyproject.toml           # Ruff linter & formatter configuration
└── requirements.txt         # Locked Python dependencies