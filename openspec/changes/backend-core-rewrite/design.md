## Context

This change is the first implementation step from `docs/backend-design.md`.
It establishes core primitives only. Models, routes, migrations, and frontend
code remain unchanged.

## Goals / Non-Goals

**Goals:**

- Centralize configuration, database session setup, security, domain errors,
  money, user scoping, pagination, and Jakarta/UTC time.
- Replace python-jose with PyJWT.
- Add cookie-auth primitives with a 7-day configurable lifetime and
  `COOKIE_SECURE`.
- Include `token_version` in JWTs and validate it through a core helper.
- Keep existing route behavior green while core helpers are introduced.

**Non-Goals:**

- Add or alter SQLAlchemy models.
- Change API routes or response schemas.
- Add Alembic migrations.
- Change frontend auth storage.
- Change balance, transaction, transfer, analytics, import, or exchange-rate
  behavior.

## Decisions

### Core module ownership

Keep configuration and database/session setup in `core/config.py` and
`core/database.py`. Add focused modules:

- `core/money.py`
- `core/security.py`
- `core/errors.py`
- `core/query.py`
- `core/time.py`

The existing `core/auth_utils.py` becomes a compatibility facade over
`core/security.py` until routes are rewritten. It does not introduce a second
JWT implementation.

### PyJWT and cookie auth

Use PyJWT for encoding and decoding. The core security module provides:

- `create_access_token(data, token_version=0)`
- `decode_access_token(token)`
- `create_auth_cookie(...)`
- `clear_auth_cookie(...)`
- `validate_token_version(payload, user_token_version)`

The cookie is HttpOnly, `SameSite=Strict`, and `Secure` from `COOKIE_SECURE`.
The lifetime is `AUTH_COOKIE_LIFETIME_DAYS`, default 7, with no sliding
renewal.

### token_version

JWT payloads include `token_version`. Core validation compares it with the
user's current version. Password-change invalidation is implemented by a
future route/model step that increments the user version; this core step only
provides validation and a helper for bumping a version.

### Domain errors

Domain exceptions are raised by services and converted by one handler. Core
error types include not found, conflict, validation, insufficient funds,
unauthenticated, forbidden, CSRF, exchange-rate unavailable, and rate limit.

### Money

`core/money.py` exports `Money = Decimal` and a cent-quantization helper.
Python and Pydantic use Decimal; no float arithmetic is accepted.

### Scoped queries

`core/query.py` provides `scoped_query(db, model, user_id)` and a shared
pagination helper. The helper applies the user predicate in one place.

### Time

`core/time.py` provides timezone-aware UTC now, Asia/Jakarta current date,
month range, and month parsing. Technical timestamps are UTC.

## Risks / Trade-offs

- [Existing routes still use old auth interfaces] -> Keep a compatibility
  facade and test both old and new helper calls.
- [Cookie auth is not wired to routes yet] -> Core primitives are tested
  independently; route wiring occurs in a later step.
- [User model has no token_version yet] -> Core validation accepts an explicit
  version and model migration occurs in a later step.
- [PyJWT dependency audit may identify advisories] -> Triage production-only
  findings by runtime reachability and document them.

## Migration Plan

No database migration is performed. Dependency lock changes are applied with
uv. The local `.venv` is recreated with Python 3.12 before validation.

## Open Questions

None.
