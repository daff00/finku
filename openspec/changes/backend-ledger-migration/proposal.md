## Why

The backend needs a signed ledger schema and a verified SQLite migration before
services and routes can be rewritten. This change establishes the target
models and migration without changing route or service behavior.

## What Changes

- Replace the old transaction model with signed ledger rows, ADJUSTMENT type,
  ADJUSTMENT category, transfer groups, dedup columns, and DB CHECK constraints.
- Add `users.token_version`.
- Add the partial unique active-account index and preflight duplicate report.
- Remove old balance, transfer-pair, ref-id, direction, and original metadata
  fields/tables.
- Add one SQLite batch-mode Alembic migration with a preflight report.
- Expand the migration verifier with independent row, total, transfer, group,
  and opening-adjustment checks.
- Keep services, routes, dependencies, and frontend code unchanged.

## Capabilities

### New Capabilities

- `backend-ledger-migration`: Defines the target ledger schema and migration
  verification contract.

### Modified Capabilities

- None.

## Impact

- `backend/app/models/models.py`
- `backend/migrations/versions/*`
- `backend/scripts/verify_ledger_migration.py`
- Migration and model tests
- No services, routes, dependencies, or frontend changes
