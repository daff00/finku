# Frontend contract changes for the backend rewrite

This is the planned frontend work list for after the backend router rewrite.
No frontend code is changed in this task. Target shapes below follow
`docs/backend-design.md`; they must be checked against the implemented routes
before frontend work starts.

| Endpoint | Current shape / behavior | Target shape / behavior |
|---|---|---|
| `POST /api/v1/auth/login` | Returns a JSON bearer token; frontend stores and sends it. | Sets an HttpOnly auth cookie; no token in JSON. Remove localStorage token handling and use cookie credentials. |
| `POST /api/v1/auth/logout` | Returns a success message; frontend clears its stored token. | Clears the auth cookie; frontend no longer manages a token. |
| `POST /api/v1/auth/refresh` | Refresh endpoint exists. | Removed; do not call it. |
| `GET/POST /api/v1/accounts/` | Collection calls use a trailing slash. | Use canonical `GET/POST /api/v1/accounts` paths. Account response fields otherwise remain stable. |
| `GET /api/v1/accounts/{id}/balance` | No current endpoint. | New `CurrentBalanceOut`: `account_id`, `currency`, `balance` as a decimal string, and UTC `as_of`. |
| `POST /api/v1/accounts/{id}/balance-adjustments` | Balance snapshots use `POST /api/v1/balances` with `account_id`, `amount`, and optional `recorded_at`. | Send `reported_balance` as a decimal string (and the adjustment note); receive the created signed ADJUSTMENT transaction. |
| `GET /api/v1/balances`, `POST /api/v1/balances`, `GET /api/v1/balances/{id}/latest` | Snapshot list/create/latest contracts. | Removed. Use account balance and balance-adjustment endpoints above. |
| `GET/POST /api/v1/transactions/` | Collection calls use a trailing slash; amounts are unsigned magnitude values. | Use canonical `/api/v1/transactions`. Responses have signed decimal-string amounts; display absolute magnitude and use the sign for direction/color. |
| `POST /api/v1/transactions` | No request idempotency header. | Send `Idempotency-Key`, generated once per form open and reused for retries. Request amount remains a positive decimal string with transaction type; response amount is signed. |
| `GET /api/v1/transactions/{id}` and `PATCH /api/v1/transactions/{id}` | Transaction response includes legacy `ref_id`, `direction`, and original amount/currency fields. | Response uses signed amount; remove legacy fields. The target model uses `transfer_group_id` to identify transfer rows (confirm whether the route exposes it). Update requests use positive amount plus type; transfer rows are immutable. |
| `POST /api/v1/transactions/transfer` | Payload includes a common `amount`, optional source/destination amounts, currencies, and `rate_applied`; no `Idempotency-Key`. | Send one positive `amount` for same-currency transfers or both positive `from_amount` and `to_amount` for cross-currency transfers. Do not send a rate. Add `Idempotency-Key`; responses contain signed transfer rows. |
| `DELETE /api/v1/transactions/{id}` | Deletes ordinary rows; transfer behavior depends on legacy pair links. | Deleting a transfer row removes its entire group. Direct fee-row deletion remains blocked. |
| `GET /api/v1/analytics/networth` | Returns total and per-account native/IDR balances. | Field names remain `total`, `per_account[].balance`, and `per_account[].idr_balance`; all money values are decimal strings, with `balance` explicitly native and IDR conversion performed once per account. |
| `GET /api/v1/analytics/monthly`, `/categories`, `/accounts` | Monthly/default period follows server-local time; expense values use the old positive-amount ledger. | Use Jakarta month boundaries and signed ledger amounts. Expense totals remain positive display magnitudes; adjustment and transfer rows are excluded. Money values are decimal strings. |
| `POST /api/v1/import/` | Trailing-slash path; result has counts and `error_details`, but no overlap warning. | Use canonical `POST /api/v1/import`. Result retains counts and `error_details` and adds `warnings`; duplicate detection is by source-row hash. |
| `GET /api/v1/exchange-rate/USD` and `GET /api/v1/exchange-rate/{from_currency}` | `rate` is a JSON number. | `rate` is a decimal string; preserve `cached`, `is_stale`, and `fetched_at`. |

The backend's production `/docs`, `/redoc`, and `/openapi.json` routes will be
disabled. The frontend must not depend on these routes in production.
