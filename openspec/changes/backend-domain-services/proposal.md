## Why

The target ledger models are in place, but the existing routes still own business rules and depend on removed snapshot-era fields. Moving those rules into tested services is required before the API can be rewritten safely.

## What Changes

- Add a single signed-ledger balance service used by account operations, transaction validation, adjustments, and analytics.
- Add account and transaction services with user scoping, current-balance insufficiency checks, and flush/recompute/rollback mutation semantics.
- Add same- and cross-currency transfer services using both native amounts, transfer groups, and source-row-only idempotency keys with replay validation.
- Add net-worth, exchange-rate, and BCA import services, including one conversion per account, stable row identity, overlap warnings, and upload limits.
- Preserve domain rules in services so routers can become thin in a subsequent change.

## Capabilities

### New Capabilities

- `backend-domain-services`: Signed-ledger business services, atomic validation, transfers, analytics, exchange rates, and statement imports.

### Modified Capabilities

None. Existing API-facing capability requirements are unchanged by this service-layer implementation.

## Impact

- `backend/app/services/` and focused service tests.
- Service-facing schemas, query/time/money utilities, parser integration, and domain errors as needed.
- No routes, database migration, frontend code, or real database migration.
