## Why

The backend rewrite has changed the frontend contract for authentication,
ledger amounts, transfers, balances, idempotency, and API errors. The frontend
still uses bearer-token storage, snapshot balance endpoints, unsigned
transaction amounts, and legacy request/response fields, so it cannot safely
consume the rewritten backend.

## What Changes

- **BREAKING**: Replace bearer-token storage with same-origin HttpOnly cookie
  authentication, remove refresh-token calls, and redirect unauthenticated
  401 responses to `/login`.
- Use canonical collection paths for accounts, transactions, and imports.
- Display signed transaction amounts by absolute magnitude and sign color;
  keep create/edit requests positive and string-valued.
- Generate one UUID `Idempotency-Key` per create form open and send it for
  transaction and transfer creation.
- Replace legacy transfer direction/rate fields with `transfer_group_id`,
  signed fee rows, and separate same/cross-currency request shapes.
- Replace snapshot balance services/hooks with current-balance and
  bank-reported balance-adjustment calls.
- Add `ADJUSTMENT` transaction/category support and display those rows.
- Use decimal-string exchange rates without float arithmetic.
- Consume the `{error, code, status_code, details}` API error shape.
- Keep the existing same-origin nginx proxy; no nginx change is required.

## Capabilities

### New Capabilities

- `frontend-contract-adjustments`: Frontend behavior required to consume the
  rewritten backend contract without changing the existing visual design.

### Modified Capabilities

None.

## Impact

- Frontend services, auth hooks, route guards, transaction forms/list rows,
  balance hooks/UI, types, currency formatting, and tests.
- No backend, database, migration, deployment, or archive work.
