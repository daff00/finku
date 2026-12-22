## Why

The backend still exposes snapshot-era route behavior and routes duplicate business logic already implemented in domain services. The approved contract needs thin, canonical endpoints over those services before the remaining security controls can be applied.

## What Changes

- Replace route-level database and financial logic with validated requests, service calls, and response schemas.
- **BREAKING** Remove `/api/v1/balances` and `/api/v1/auth/refresh`; add current-balance and balance-adjustment account endpoints.
- **BREAKING** Use the configured HttpOnly auth cookie for login, logout, and authenticated requests; login no longer returns a bearer token.
- Canonicalize transaction and import collection paths without trailing-slash route aliases.
- Expose signed transaction amounts, `Idempotency-Key` behavior, current ledger balances, and normalized import warnings through the API.
- Replace legacy route tests with contract tests; keep the frontend source unchanged.

## Capabilities

### New Capabilities
- `backend-api-contract`: Canonical service-backed routes, schemas, pagination, and response behavior.

### Modified Capabilities
- `local-admin-auth`: Cookie authentication and removal of the refresh endpoint.
- `balance-snapshots`: Replace snapshot API behavior with ledger balance and adjustment endpoints.
- `api-idempotency`: Use client idempotency keys and transfer-group deletion semantics.
- `bank-statement-import`: Canonical import route and warning-bearing result contract.
- `multi-currency-transactions`: Signed amounts and explicit same-/cross-currency transfer payloads.

## Impact

Affected backend API routes, dependencies, schemas, exception mapping, and route tests. The approved contract is in `docs/backend-design.md` section 8. Frontend source changes are explicitly out of scope; the anticipated API impacts are listed in `docs/frontend-contract-changes.md`. Security middleware and token-version enforcement remain in the subsequent security change.
