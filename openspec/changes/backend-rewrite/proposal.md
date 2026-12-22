## Why

The backend has accumulated route-level business rules, duplicated money/balance
logic, and data-model concepts that make the current behavior difficult to
verify and safely change. A controlled rewrite is needed to preserve the
existing API contract where possible while establishing clear service,
model, and core boundaries and a verifiable migration path.

## What Changes

- Establish a backend design with thin routers, service-owned business rules,
  model-owned schema, and core-owned configuration, security, errors, and
  database concerns.
- Replace route-level balance and conversion logic with shared ledger,
  balance, pagination, date-range, and exchange-rate services.
- Evaluate and document the proposed transaction-ledger model, including
  adjustments, transfer groups, UTC timestamps, Jakarta date boundaries,
  and per-source-row import deduplication.
- Characterize the current API contract and behavior before any application
  code changes.
- Define a SQLite migration and per-account verification script that proves
  old and new balances match to the cent, with a backup/restore rollback path.
- Perform a severity-ranked security review and list explicit decisions needed
  before implementation.
- **BREAKING**: Any accepted API contract changes, schema removals, or renamed
  endpoints will be called out in `docs/backend-design.md` and require
  frontend adjustments in Stage 2.

## Capabilities

### New Capabilities

- `backend-ledger`: Defines the transaction-ledger, adjustment, transfer-group,
  balance, and migration behavior for the rewritten backend.

### Modified Capabilities

- `balance-snapshots`: The accepted design may replace snapshot-based
  calculation with ledger-derived balances and explicit adjustments.
- `api-idempotency`: Manual-entry retries and import deduplication may be
  separated so identical legitimate events remain valid.
- `multi-currency-transactions`: The accepted design may require account-native
  ledger amounts and exactly-once conversion for net worth.
- `bank-statement-import`: The accepted design may use per-source-row hashes
  and keep BCA PDF import as the only production parser.
- `local-admin-auth`: Security hardening decisions may change login, admin-key,
  JWT, and production documentation exposure behavior.

## Impact

- Backend modules under `backend/app/`, Alembic migrations, backend tests, and
  temporary database fixtures.
- `docs/contract/openapi-before.json`, `docs/backend-design.md`, and migration
  verification tooling.
- Frontend types/services/hooks only if the accepted design changes an API
  contract.
- OpenSpec specs and project documentation after Stage 2 implementation.
