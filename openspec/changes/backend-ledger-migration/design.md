## Context

This change implements the models and one Alembic migration from
`docs/backend-design.md`. It deliberately stops before services, routes, and
dependency wiring.

## Goals / Non-Goals

**Goals:**

- Target SQLAlchemy 2.0 Mapped models for the signed ledger.
- One SQLite batch-mode migration with a preflight report.
- Realistic old-schema fixture and independent migration verifier.
- Preserve old/current balances to the cent and verify USD native + IDR values.
- Record a rollback decision and pending step-3 tasks.

**Non-Goals:**

- Rewrite services or routes.
- Wire `get_current_user`, Origin validation, or admin-key constant-time
  comparison.
- Remove `auth_utils.py`.
- Touch real `finku.db` or `/data`.

## Decisions

### Schema

Transactions use signed `Numeric(18,2)` amounts. `INCOME` is positive,
`EXPENSE` negative, and `ADJUSTMENT`/`TRANSFER` may be either sign but not zero.
`transfer_group_id` replaces pair/direction/fee-link fields.

The old `balances` table is dropped. `ref_id`, `direction`, `original_amount`,
and `original_currency` are dropped. `idempotency_key` and `source_row_hash`
are separate columns.

### Migration

Use one Alembic revision with `op.batch_alter_table` for every SQLite table
change. The preflight report includes:

- active-account duplicate groups and resolved names
- `original_*` row count
- balance-entry candidate INCOME notes
- malformed transfer-pair rows

### Verification

The verifier reads before/after databases independently and checks:

- account and transaction row counts
- total INCOME
- total absolute EXPENSE
- net transfer balance
- every transfer group invariant
- opening adjustment recomputation
- native and IDR balances for USD accounts

The verifier exits 1 on any mismatch or missing account.

## Risks / Trade-offs

- [Old routes may fail against target schema] -> Mark only schema-coupled tests
  expected-fail or skip and document why.
- [SQLite batch migration can be lossy] -> Use one temporary copy and verify
  every account before any real deployment.
- [Opening adjustments can be large] -> Flag accounts without a real snapshot
  and require review.

## Migration Plan

Run against a copy of a verified backup only. If verification fails, restore
from backup. A downgrade is not the primary rollback because it would reverse
the migration without independently proving data restoration; restore from
backup is the recommended rollback. A downgrade may be used only in a
temporary test database.

## Open Questions

None.
