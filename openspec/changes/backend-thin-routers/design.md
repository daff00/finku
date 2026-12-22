## Context

The target SQLAlchemy models and domain services are already in place, but the
current FastAPI routers still query the removed snapshot and transfer-pair
models directly. Authentication still reads bearer headers, collection routes
include legacy slash paths, and several response schemas describe fields that
no longer exist.

## Goals / Non-Goals

**Goals:**
- Make routers thin adapters that validate input, delegate to domain services,
  and serialize explicit response schemas.
- Implement the approved section 8 contract, including cookie auth, account
  ledger balance and adjustment endpoints, signed transaction responses,
  idempotency headers, and removal of obsolete routes.
- Re-enable route tests against the new model and service contract.

**Non-Goals:**
- Implement Origin middleware, token-version enforcement, login throttling,
  constant-time admin-key comparison, production docs settings, or remove the
  auth utility facade; those belong to the subsequent security change.
- Modify frontend source, add bank parsers, run a data migration, or introduce
  compatibility aliases for removed endpoints.

## Decisions

1. **Routers delegate to existing services.** Account, transaction, transfer,
   analytics, exchange-rate, and import routes call their corresponding
   service functions. This keeps user scoping, balance checks, rollback,
   duplicate handling, and conversion rules in one place. Direct route-level
   ORM business logic and a generic repository abstraction are rejected.
2. **Use explicit Pydantic request and response models.** Money remains
   `Decimal` at the Python boundary and serializes as decimal strings. The
   transaction request accepts a positive amount and type; services determine
   its sign. Cross-currency transfer requests carry both native amounts.
3. **Authenticate with the configured HttpOnly cookie.** Login issues the
   existing security helper's cookie and returns a non-token success payload;
   logout clears it. The dependency reads only that cookie. Bearer fallback
   and `/auth/refresh` are not retained as compatibility paths.
4. **Expose the ledger rather than snapshots.** Account creation does not
   create a balance row. `GET /accounts/{id}/balance` calls
   `account_balance`; adjustment POST calls `create_balance_adjustment`.
   `/api/v1/balances` is no longer registered.
5. **Use canonical collection paths.** Register `""`, not `"/"`, for
   transaction and import collections. The API contract is the no-trailing-
   slash path; no explicit alias is registered.
6. **Keep the existing safe exception boundary.** Domain exceptions flow to the
   domain error handler. Routers do not translate service exceptions into
   success-shaped responses or leak internal details.
7. **Keep exchange administration behavior explicit.** The current single
   administrator identity check is preserved for cache clearing until the
   security change establishes any replacement policy.

## Risks / Trade-offs

- [Cookie auth changes the frontend integration contract] → Keep frontend
  source untouched here and maintain the endpoint/shape handoff in
  `docs/frontend-contract-changes.md`.
- [Removing snapshot and refresh routes breaks old clients] → Do not add
  compatibility aliases; document the replacements and verify canonical API
  paths directly.
- [Async analytics can invoke external rate lookup] → Keep provider and cache
  behavior inside the exchange-rate service and let domain errors reach the
  shared handler.
- [A zero-difference adjustment has no valid non-zero ledger row] → Return
  `null` with HTTP 200 when no adjustment is required.

## Migration Plan

No database migration is part of this change. Deploy the application only with
the target schema already present on a disposable/test database. Replace
routers and schemas, run route and full backend suites, and inspect OpenAPI for
canonical paths. Do not run Alembic against a real database. Roll back the
application code as a unit if verification fails; the next security change
remains separate.

## Open Questions

None. The response and route behavior follows `docs/backend-design.md`
section 8.
