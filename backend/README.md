# Finku — Backend

> REST API for Finku personal finance tracker, built with FastAPI + SQLAlchemy + SQLite.

## Tech Stack
- **Python** 3.12
- **FastAPI** 0.141.x
- **SQLAlchemy** 2.0.x
- **Alembic** — database migrations
- **SQLite** — local database (PostgreSQL-ready)
- **uv** — package manager

## Project Structure
```
backend/
├── app/
│ ├── api/
│ │ └── routes/ # API route handlers
│ ├── core/
│ │ ├── config.py # Environment settings
│ │ └── database.py # SQLAlchemy engine + session
│ ├── models/
│ │ └── models.py # Database table definitions
│ ├── parsers/ # Bank statement PDF parsers (BCA currently supported)
│ ├── schemas/
│ │ └── schemas.py # Pydantic request/response models
│ └── services/ # Business logic
├── migrations/ # Alembic migration files
├── .env.example # Environment variable template
├── pyproject.toml # Dependencies
└── main.py # App entry point
```

## Setup

```bash
# 1. Create virtual environment
uv venv --python 3.12
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 2. Install dependencies
uv sync

# 3. Set up environment variables
cp .env.example .env
# Edit .env and set your SECRET_KEY

# 4. Run database migrations
alembic upgrade head

# 5. Start development server
fastapi dev app/main.py
```

## API Endpoints

Base URL: `http://localhost:8000/api/v1`

### Accounts
| Method | Endpoint | Description |
|---|---|---|
| GET | `/accounts` | List all accounts |
| POST | `/accounts` | Create account |
| GET | `/accounts/{id}` | Get account detail |
| PATCH | `/accounts/{id}` | Update account |
| DELETE | `/accounts/{id}` | Soft delete account |

### Transactions
| Method | Endpoint | Description |
|---|---|---|
| GET | `/transactions` | List transactions (filterable) |
| POST | `/transactions` | Create transaction |
| GET | `/transactions/{id}` | Get transaction detail |
| PATCH | `/transactions/{id}` | Update transaction |
| DELETE | `/transactions/{id}` | Delete transaction |
| POST | `/transactions/transfer` | Internal transfer |

### Balances
| Method | Endpoint | Description |
|---|---|---|
| GET | `/balances` | List balance snapshots |
| POST | `/balances` | Create balance snapshot |

### Analytics
| Method | Endpoint | Description |
|---|---|---|
| GET | `/analytics/networth` | Net worth across all accounts |
| GET | `/analytics/monthly` | Monthly income vs expenses |
| GET | `/analytics/categories` | Spending by category |

### Import
| Method | Endpoint | Description |
|---|---|---|
| POST | `/import/` | Import BCA PDF bank statement |

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy connection string | `sqlite:///./finku.db` |
| `SECRET_KEY` | JWT signing key | — |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiry | `10080` (7 days) |
| `ALLOWED_ORIGINS` | CORS allowed origins | `http://localhost:5173` |
| `LOGIN_RATE_LIMIT` | Login attempts per client IP and normalized username | `10/minute` |
| `FORWARDED_ALLOW_IPS` | Proxy networks trusted to supply forwarded client IP headers | `172.28.0.0/24` |
| `ENVIRONMENT` | Runtime environment; prevents development seeding in production | `development` |

`ALLOWED_ORIGINS` must list each browser origin exactly (scheme and host,
including any non-default port, with no path). Unsafe requests require a
matching `Origin`; missing or unlisted origins receive HTTP 403. Safe `GET`,
`HEAD`, and `OPTIONS` requests skip this check. Set `LOGIN_RATE_LIMIT` in
`backend/.env` to adjust the per-minute login-attempt limit for each client IP
and normalized username.

`FORWARDED_ALLOW_IPS` is the Uvicorn trusted-proxy network. Docker Compose
uses the fixed `172.28.0.0/24` network subnet by default, so only nginx
containers on that network may supply `X-Forwarded-For`. Override the value
in the root `.env` when a different compose network is required.

### Verify proxy client IP

After `docker compose up -d --build`, make a request through nginx:

```bash
curl.exe http://localhost:8080/health
docker compose logs backend --since 1m
```

Confirm the backend request log contains `client=<browser-client-IP>` rather
than the nginx container address.