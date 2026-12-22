## Why

The backend rewrite needs a stable core foundation before models, routes, or
migrations change. This step isolates configuration, database session
setup, security, domain errors, money, scoped queries, and Jakarta/UTC time
without changing application routes or data schema.

## What Changes

- Add a single `Money` type for Decimal models and schemas.
- Add one scoped-query helper that applies the authenticated user's ownership
  predicate.
- Add one domain-error hierarchy and a single handler.
- Add PyJWT-based JWT helpers and HttpOnly cookie auth primitives.
- Include `token_version` in JWTs and validate it against the user record.
- Add configurable cookie lifetime and `COOKIE_SECURE`.
- Add a single Jakarta/UTC time module.
- Keep models, routes, migrations, and existing API behavior untouched.

## Capabilities

### New Capabilities

- `backend-core`: Defines the shared core primitives used by the backend
  rewrite.

### Modified Capabilities

- `local-admin-auth`: Core auth helpers use PyJWT, cookie auth, and
  `token_version` invalidation.

## Impact

- `backend/app/core/*`
- Core-focused backend tests
- `backend/pyproject.toml` and `backend/uv.lock`
- No model, route, migration, frontend, or data changes
