## Context

The current backend has route-level business rules, repeated ownership
filters, snapshot-based balance calculation, and a transfer-pair model.
The existing API contract is frozen in `docs/contract/openapi-before.json`.
The detailed Stage 1 evaluation is in `docs/backend-design.md`.

## Goals / Non-Goals

**Goals:**

- Preserve existing features where practical while making the backend
  independently verifiable.
- Put all business rules in services and all ownership predicates behind one
  scoped-query helper.
- Use one signed-ledger balance function for display, validation, and net
  worth.
- Keep an audit-only bank-balance record, but never use it as a calculation
  source.
- Remove `TransferPair`, `direction`, and `fee_transaction_id`.
- Keep BCA PDF import as the only production parser.
- Define a verified migration and rollback path.

**Non-Goals:**

- Implement the rewrite in Stage 1.
- Expand bank parsers or CSV support.
- Add a generic repository, unit-of-work layer, or transfer-group table.
- Redesign the frontend.
- Support PostgreSQL or multi-replica SQLite.

## Decisions

### Ledger and balance

Use signed transaction amounts and `balance = SUM(account transactions)`.
Create explicit `ADJUSTMENT` rows for opening balances and bank-balance
corrections. Keep `balance_records` only as audit evidence.

Rationale: snapshots are not needed to calculate a balance, and a single
ledger sum removes snapshot cutoff and route-level formula drift.

Alternative rejected: keep snapshot-based calculation. It requires a cutoff,
historical edit exceptions, and duplicate formulas.

### Transfers

Use `transfer_group_id` on transaction rows and signed amounts. A transfer
has two rows; a fee is a negative `EXPENSE` row in the same group.

Rationale: this removes `TransferPair`, `direction`, and
`fee_transaction_id` while preserving atomic group deletion.

Alternative rejected: keep the current model. It is more complex and requires
pair-table joins and direction inference.

### Multi-currency

Store all ledger amounts in the account currency. Convert active account
balances to IDR exactly once for net worth. Use the shared exchange-rate
service and never invent a rate.

Rationale: conversion at the account boundary avoids per-transaction rounding
and mixed-currency aggregation.

### Time

Store transaction dates as `DATE` and technical timestamps as UTC. Compute
current dates and month ranges in Asia/Jakarta in one place.

Rationale: one business clock removes server/browser/month-boundary drift.

### Deduplication

Manual entry uses an optional client `Idempotency-Key`; identical manual
business events without a key are allowed. Import deduplicates by a stable
per-source-row hash with occurrence index.

Rationale: business-event equality is not retry identity.

### Import

Keep BCA PDF as the only production parser. Remove empty parser paths and the
registry if direct BCA routing is sufficient.

Rationale: speculative parser abstractions carry no weight.

## Risks / Trade-offs

- [Signed amounts change API response semantics] -> Keep positive request
  amounts and document signed response values; frontend types/services are
  adjusted only where required.
- [Audit-only balance records remain] -> They never participate in balance
  calculation and are verified separately.
- [JWT storage is security-sensitive] -> Keep the decision open until the
  user approves HttpOnly cookie refresh or the existing Bearer flow.
- [Migration can produce a mismatch] -> Run the verifier on a temporary copy
  and restore from backup on failure.
- [Cross-currency transfer rate is auditable] -> Persist rate, fetch time,
  and stale status on the transfer rows.

## Migration Plan

1. Back up the real database.
2. Copy the backup to a temporary path.
3. Apply the Alembic migration with SQLite batch mode.
4. Sign existing transaction amounts and assign transfer groups.
5. Create the adjustment needed to preserve each old current balance.
6. Preserve non-epoch balance history in `balance_records`.
7. Run `backend/scripts/verify_ledger_migration.py`.
8. Restore from backup if verification fails.

## Open Questions

The unresolved decisions are listed in `docs/backend-design.md` section 14.
They must be approved before Stage 2 implementation.
