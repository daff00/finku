## Context

The target SQLAlchemy models and signed-ledger migration are in place, but the
existing routes and `services/balances.py` still contain snapshot-era
assumptions. This change establishes the business layer before routers are
replaced. The signed transaction amount is account-native `Decimal`; there is
no balance snapshot table or transfer-pair model.

## Goals / Non-Goals

**Goals:**

- Provide focused services for ledger balances, accounts, ordinary
  transactions, transfers, balance adjustments, analytics, exchange rates,
  and BCA PDF imports.
- Scope every financial query to the authenticated `user_id`.
- Keep mutations atomic at the service boundary: flush, recompute affected
  current balances, and roll back if a business rule fails.
- Preserve request idempotency separately from imported source-row identity.

**Non-Goals:**

- Replace HTTP routes or change the frontend in this change.
- Run a migration on a real database.
- Add parser formats or exchange-rate fallbacks.
- Reintroduce balance snapshots, transfer-pair rows, or cross-currency
  transfer-rate calculations.

## Decisions

### Single ledger balance

`services/ledger.py` will expose `account_balance(db, user_id, account_id,
as_of=None)`. It will use the shared scoped-query helper, sum signed rows, and
quantize to cents. A current-balance call caps `as_of` at the Jakarta date so
future-dated transactions do not affect available funds. Snapshot-era
`services/balances.py` will be replaced by this implementation.

Alternative considered: keep the old snapshot-plus-transactions helper.
Rejected because the target schema drops snapshots and signed rows already
represent all balance effects.

### Service-owned unit of work

Services receive the existing SQLAlchemy `Session`, add or mutate rows, flush,
and recompute affected balances before returning. If a business rule fails,
the service rolls back before raising a domain error. Successful services do
not commit; the request/session boundary remains responsible for commit.
Update and delete flows validate the resulting current balance, not every
historical date.

Alternative considered: commit in each service. Rejected because it prevents
routers or callers from combining service work into one request transaction.

### Transfer rows and idempotency

`services/transfers.py` will create two signed `TRANSFER` rows sharing a
group ID and, when requested, one negative `EXPENSE` fee row. Same-currency
transfers use one positive amount for both legs. Cross-currency transfers
require both positive native amounts and never call exchange-rate logic.
Only the source transfer row stores the request's `idempotency_key`.

Replay checks load the original rows by user and source key, compare the
normalized request to the persisted group, and return the original result
only for an identical payload. Reuse with a different payload raises
`ValidationError` (HTTP 422). The partner and fee rows do not store the key.

Alternative considered: persist a second idempotency hash field. Rejected
because the target schema has no such field and persisted transfer rows contain
the normalized payload needed for comparison.

### Analytics and exchange rates

Analytics obtains each active account's native balance from `account_balance`.
IDR accounts are added without conversion; each non-IDR account is converted
once by `services/exchange_rate.py`, then included in the IDR total. Rates are
`Decimal`, cached per currency pair, and never replaced with a hardcoded
fallback. A required unavailable rate raises the existing 503 domain error.

Alternative considered: convert transaction rows individually. Rejected
because it would apply rates multiple times and lose native-balance
reconciliation.

### Imports

The import service will accept only a BCA PDF with PDF content type and magic
bytes and a maximum size of 10 MiB. It will calculate stable per-row SHA-256
identity from account, date, signed type/amount, description, and a running
balance or same-row occurrence ordinal. Existing PDF rows in the statement
period produce a warning, but row hashes decide which rows are duplicates.

Alternative considered: hash the whole uploaded file. Rejected because it
cannot distinguish duplicate rows within one statement and is not stable at
the row level.

## Risks / Trade-offs

- [The legacy routers still expect removed models] → Keep router changes out
  of this change and exercise service behavior directly; router integration
  follows separately.
- [A failed flush may leave a session unusable] → Roll back on service rule
  failures and test that no partial mutation remains.
- [Persisted rows may not encode a request field needed for replay equality]
  → Keep the transfer payload limited to fields represented by source,
  destination, and optional fee rows; add a schema decision before expanding
  the request contract.
- [PDF parsing can consume CPU on adversarial files] → Enforce content type,
  magic-byte and size limits here; parser page/word limits remain a separate
  parser safeguard and must fail explicitly.

## Migration Plan

No schema migration is required. Add the services and focused tests, run the
focused service tests and full backend suite, and leave the database untouched.
Rollback is a code revert; no persisted data format changes in this step.

## Open Questions

None.
