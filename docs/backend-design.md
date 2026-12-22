# Backend Rewrite Design

Status: Approved implementation baseline. Backend domain services are implemented;
thin routers and security tasks remain pending review.

This document records the accepted backend rewrite decisions and contract.
Implementation proceeds in separate, review-gated OpenSpec changes.

## 1. Characterization and evidence

The current API contract was exported to
`docs/contract/openapi-before.json` with a temporary database URL.

The characterization suite is
`backend/tests/test_backend_rewrite_characterization.py`. It covers:

- auth login and admin-only registration
- account baseline and transaction creation
- duplicate manual transaction behavior
- transfer creation, fee linkage, and direct fee deletion
- the BCA -> Cash 400,000 net-worth case
- category analytics
- BCA PDF import and re-import
- exchange-rate fresh-response behavior
- OpenAPI route presence

The suite has one explicit xfail for the known negative-expense bug:

- `test_negative_expense_is_rejected` is marked `strict=True` and expects
  HTTP 400. The current API accepts the negative expense, so the test xfails.

The current behavior that is intentionally frozen but is known to be
incorrect is:

- manual identical entries are rejected with HTTP 409
- negative expense amounts can be accepted
- cross-currency transfer rate validation is incomplete
- historical transaction edits can use the wrong balance
- BCA import does not reconcile running balances
- current-month calculations use server/browser clocks instead of one Jakarta
  business clock

## 2. Design principles

### Simplicity

- Remove empty parser implementations, unused config, duplicate routes, and
  compatibility shims.
- Keep one production parser: BCA PDF.
- Prefer signed ledger amounts and a `transfer_group_id` over `TransferPair`,
  `direction`, and `fee_transaction_id`.
- Use ADJUSTMENT rows, with `note` and `created_at`, as the audit trail for
  bank-reported balance corrections. Do not add a separate balance table.

### Clear layers

- Routers parse HTTP input, call one service, and return a response.
- Services own all business rules and transactions.
- Models own database schema and relationships.
- Core owns configuration, database/session setup, security, domain errors,
  money, scoped queries, pagination, and Jakarta/UTC time.
- Parsers only parse a statement into normalized rows.

### DRY

- One scoped-query helper adds the authenticated user's ownership predicate.
- One `account_balance` function is used for display, validation, and net
  worth.
- One exchange-rate/conversion service owns provider fetch, cache, stale
  handling, and Decimal conversion.
- One money type is shared by models and schemas.
- One domain exception set and one handler produce API errors.
- One pagination utility and one date-range utility are shared by routes and
  services.

### Explicit over clever

- Small functions with obvious names.
- No reflection-based query abstraction.
- No generic repository or unit-of-work layer.
- No speculative support for CSV or unimplemented banks.

## 3. Target module layout

The rewrite will use focused modules instead of route-level business logic:

```text
backend/app/
  core/
    config.py
    database.py
    money.py
    security.py
    errors.py
    query.py
    time.py
  models/
    user.py
    account.py
    transaction.py
  schemas/
    auth.py
    account.py
    transaction.py
    analytics.py
    exchange_rate.py
    import_result.py
  services/
    accounts.py
    ledger.py
    transactions.py
    transfers.py
    analytics.py
    exchange_rate.py
    import_service.py
  api/routes/
    auth.py
    accounts.py
    transactions.py
    analytics.py
    exchange_rate.py
    imports.py
  parsers/
    base.py
    bca.py
  main.py
```

This layout is intentionally shallow. `services/ledger.py` owns balance rules;
`services/transactions.py` owns ordinary transaction rules;
`services/transfers.py` owns transfer-group rules. `services/analytics.py`
uses `ledger.account_balance` for net worth and shared date-range utilities for
cash-flow summaries. `schemas/account.py` contains the current-balance and
balance-adjustment request/response schemas; there is no separate balance
schema module or route.

## 4. Data model

### 4.1 Tables

#### users

- `id` integer primary key
- `username` string(50), non-null, unique
- `password_hash` string(255), non-null
- `display_name` string(100), non-null
- `is_active` boolean, non-null
- `token_version` integer, non-null, default 0
- `created_at` UTC timestamp, non-null

#### accounts

- `id` integer primary key
- `user_id` foreign key to `users.id`, non-null
- `parent_id` foreign key to `accounts.id`, nullable
- `account_number` string(4), nullable
- `name` string(100), non-null
- `bank` enum, non-null
- `type` enum, non-null
- `color` string(20), non-null
- `currency` enum (`IDR`, `USD`), non-null
- `is_active` boolean, non-null
- `created_at` UTC timestamp, non-null

Indexes:

- `(user_id, is_active)`
- Partial unique index `(user_id, name, currency) WHERE is_active = 1`

Before adding the partial unique index, the migration runs a preflight query
for active accounts with the same `(user_id, name, currency)`. Each duplicate
is resolved by suffixing the later account's name with `(2)`, `(3)`, and so
on, incrementing until the name is unique. Account IDs and transactions remain
unchanged. The migration reports the duplicate count and each rename.

#### transactions

- `id` integer primary key
- `user_id` foreign key to `users.id`, non-null
- `account_id` foreign key to `accounts.id`, non-null
- `date` SQL `DATE`, non-null
- `amount` `Numeric(18,2)`, signed, non-null
- `type` enum (`INCOME`, `EXPENSE`, `TRANSFER`, `ADJUSTMENT`)
- `category` enum, non-null, including `ADJUSTMENT`
- `note` string(255), non-null
- `source` enum (`MANUAL`, `PDF`, `MIGRATION`), non-null
- `currency` enum (`IDR`, `USD`), non-null
- `transfer_group_id` string(36), nullable
- `idempotency_key` string(64), nullable, stored only on the source row of a
  transfer group
- `source_row_hash` string(64), nullable
- `created_at` UTC timestamp, non-null
- `updated_at` UTC timestamp, non-null

Constraints and indexes:

- `amount != 0`
- `INCOME` requires `amount > 0`
- `EXPENSE` requires `amount < 0`
- `ADJUSTMENT` and `TRANSFER` may be positive or negative, but not zero
- `idempotency_key` is unique per `(user_id, idempotency_key)`
- `source_row_hash` is unique per `(user_id, source_row_hash)`
- `transfer_group_id` is required for `TRANSFER` rows
- `(user_id, account_id, date)` index
- `(user_id, type, date)` index
- `(transfer_group_id)` index
- `(user_id, idempotency_key)` unique index
- `(user_id, source_row_hash)` unique index

The import hash is built from account ID, transaction date, signed
direction/type, amount, description, and either the BCA running-balance
column or an occurrence ordinal:

```text
source_row_hash =
  SHA256(
    account_id
    | date
    | type
    | amount
    | description
    | running_balance_or_occurrence_ordinal
  )
```

The running-balance column is preferred because it distinguishes two identical
rows in the same PDF. When the BCA statement does not expose a usable running
balance, the parser uses the row's occurrence ordinal within the file as the
fallback. The ordinal is not a global row number; it is the occurrence index
for the same normalized row, so two Rp 19,400 purchases on one day remain
distinct.

The uploaded PDF bytes are not part of the row identity. Re-uploading the same
statement therefore uses the same row hashes, while the same account/date/type/
amount/description values in a different statement are also eligible to
deduplicate when the running balance or occurrence ordinal matches.

Before importing, the service checks whether the target account already has
`source=PDF` rows inside the statement period. If any overlap exists, the
import result includes a clear warning that existing PDF rows overlap the
statement period and that duplicate rows will be skipped by source-row hash.
The warning does not block the import.

For ordinary transactions, the idempotency key is stored on that transaction.
For a transfer, the key is stored only on the source row. It is not copied to
the destination or fee rows, so the unique `(user_id, idempotency_key)` index
does not fail on the second row.

Replay semantics:

- Same key and same normalized payload: return the original result.
- Same key and a different normalized payload: return HTTP 422.
- A key is scoped to the authenticated user.

`idempotency_key` and `source_row_hash` remain separate columns. The
recommendation is **no merge**: `idempotency_key` is a client request-retry
token with a form-open lifetime, while `source_row_hash` is a deterministic
source-row identity with a source-file lifetime. Combining them would blur
request retry semantics with import source identity and would require a
synthetic `kind` discriminator that carries no additional behavior.

The following old fields are removed:

- `ref_id`, because it was a business-event hash that rejected legitimate
  identical manual entries
- `direction`, because signed amounts plus `transfer_group_id` replace it
- `original_amount` and `original_currency`, because they had no enforced
  conversion contract and were not used by reports
- transfer rate fields, because transfers use both user-supplied amounts and
  never use or store an exchange rate

ADJUSTMENT rows are the audit trail. Their `note` records why the adjustment
was made and `created_at` records when it was created. The old balance table
is dropped; it is not migrated to a separate audit table.

The frontend `CategoryEnum` and category label map add `ADJUSTMENT`, so
adjustment rows can be identified without a visual redesign.

#### Removed tables

- `TransferPair` is removed.
- The old `balances` table is dropped after a verified backup.
- No epoch baseline row is created.

### 4.2 Transfer model decision

The proposed `transfer_group_id` model is accepted with one change:

- `amount` is signed.
- Source transfer row: negative.
- Destination transfer row: positive.
- Fee row: negative `EXPENSE`.
- All rows share one `transfer_group_id`.
- No `direction` field and no `TransferPair` table.

This is simpler than keeping `TransferPair + direction + fee_transaction_id`.
The current model requires a separate pair table, direction inference, and a
fee link. The target model needs only a UUID on transaction rows and a signed
amount. Deleting a transfer selects all rows with the group ID and deletes
them atomically.

The invariants are:

- A same-currency transfer group has exactly two transfer rows with opposite
  signs and a sum of zero. Optional fee rows are negative EXPENSE rows and are
  excluded from the two-row transfer sum.
- A cross-currency transfer group has exactly two transfer rows with opposite
  signs. Both amounts come from the user in their account-native currencies;
  the rows cannot be summed across currencies. Optional fee rows are negative
  EXPENSE rows in the same group.

Cross-currency transfers never use or store an exchange rate. A separate
`transfer_groups` table is not needed: account IDs and signed amounts identify
the legs, and the optional fee is an ordinary negative EXPENSE row.

### 4.3 Money

`core/money.py` exports one `Money` type used by SQLAlchemy models and Pydantic
schemas:

- Python: `Decimal`
- Database: `Numeric(18,2)`
- API JSON: string
- TypeScript: string

No Python or TypeScript float is used for money. Exchange rates are Decimal
values, not floats.

## 5. Balance function

The only account-balance function is:

```python
def account_balance(
    db,
    user_id,
    account_id,
    *,
    as_of: date | None = None,
) -> Decimal:
    ...
```

Behavior:

1. Use `scoped_query(db, Transaction, user_id)` so the user predicate is added
   in one place.
2. Filter by `account_id`.
3. If `as_of` is set, include rows with `date <= as_of`.
4. Sum signed `amount` values.
5. Quantize to cents.

The current-balance endpoint is capped at today in Asia/Jakarta. It does not
include future-dated transactions. This is the recommended policy: a current
balance must describe the balance available now, and future-dated entries
should remain visible in the transaction list but not affect the current
balance. The endpoint's `as_of` value is the Jakarta calendar date converted
to a UTC timestamp for the response.

`account_balance` is used by:

- current-balance display
- transaction and transfer validation
- net-worth analytics
- account balance adjustment
- current-balance responses

No snapshot is consulted. No epoch baseline is created.

The `replace` parameter is removed. A mutation applies its change inside the
current database transaction, flushes it, and recomputes `account_balance`.
If a business rule fails, the transaction is rolled back. This pattern is
used for create, update, delete, transfer, and balance-adjustment operations.

A bank-reported balance is converted to an adjustment using the same
`account_balance` function:

```text
adjustment_amount = reported_balance - account_balance(...)
```

The adjustment is excluded from income and expense analytics.

The insufficient-funds check applies to the current balance only, not to every
historical date. This is the recommended policy because current funds are the
observable guard against an overdraft, while replaying every historical
balance for a backdated edit would require a separate historical ledger and
would make ordinary corrections ambiguous. A backdated mutation is still
validated against the current balance after flush; it is not validated at
each date in the past.

## 6. Time rules

`core/time.py` is the only place for business time:

- `utc_now()` returns a timezone-aware UTC timestamp.
- `today_in_jakarta()` returns the current Asia/Jakarta calendar date.
- `month_range(year, month)` returns inclusive date boundaries.
- `parse_month(value)` validates `YYYY-MM`.

Stored transaction dates remain SQL `DATE`. Technical timestamps are UTC.
Current-month defaults, analytics month boundaries, and parser period
fallbacks use Jakarta calendar dates.

## 7. Exchange-rate and conversion service

`services/exchange_rate.py` owns:

- provider fetch
- in-memory pair cache
- stale-rate handling
- Decimal parsing
- conversion to IDR

Rules:

- No hardcoded fallback rate.
- Provider failure with no matching cached rate returns HTTP 503.
- Provider failure with a matching cached rate returns stale data with
  `is_stale=true`.
- A required account conversion happens exactly once per account.
- Net worth converts each active account's native balance to IDR once, then
  sums.
- Exchange rates are used only for net-worth display. They are not used for
  transfers.
- Cross-currency transfer requests take both amounts from the user. No
  exchange rate is requested, calculated, confirmed, or stored for a transfer.
- A stale exchange rate is flagged in the net-worth response. It is never
  replaced by a hardcoded or made-up rate.

## 8. API contract decisions

The current contract is frozen in `docs/contract/openapi-before.json`.

| Current endpoint | Decision | Target contract and frontend impact |
|---|---|---|
| `GET /` | Keep | No change. |
| `GET /health` | Keep | No change. |
| `POST /api/v1/auth/register` | Keep | Admin key comparison becomes constant-time. Frontend no change. |
| `POST /api/v1/auth/login` | Keep | Sets one HttpOnly, configurable-Secure, SameSite=Strict cookie. No JSON token. Frontend removes localStorage token use. |
| `POST /api/v1/auth/logout` | Keep | Clears the auth cookie. Frontend removes localStorage token use. |
| `POST /api/v1/auth/refresh` | Remove | No refresh endpoint or refresh token. |
| `GET /api/v1/auth/me` | Keep | No change. |
| `PATCH /api/v1/auth/me` | Keep | No change. |
| `POST /api/v1/auth/change-password` | Keep | No change. |
| `GET /api/v1/accounts` | Keep | Canonical route only; no trailing-slash alias. |
| `POST /api/v1/accounts` | Keep | No epoch baseline; response unchanged. |
| `GET /api/v1/accounts/{id}` | Keep | No change. |
| `GET /api/v1/accounts/{id}/transactions` | Keep | Uses shared pagination. |
| `POST /api/v1/accounts/{id}/balance-adjustments` | Add | Input is `reported_balance` as a Decimal string. The server computes the difference against the current ledger and creates one signed ADJUSTMENT. Frontend adds a service/type and uses the returned transaction response. |
| `GET /api/v1/accounts/{id}/balance` | Add | Returns `CurrentBalanceOut` (`account_id`, `currency`, `balance`, `as_of`). `as_of` is a UTC timestamp. Frontend adds a service/type. |
| `PATCH /api/v1/accounts/{id}` | Keep | No change. |
| `DELETE /api/v1/accounts/{id}` | Keep | Idempotent behavior remains. |
| `GET /api/v1/transactions` | Canonicalize | Remove the trailing-slash alias. Responses expose signed amounts. Frontend display uses the absolute value and colors by sign. |
| `POST /api/v1/transactions` | Canonicalize | Remove the trailing-slash alias. The request uses a positive amount plus type; the server derives the sign. The frontend sends `Idempotency-Key` generated once per form open and disables submit while pending. |
| `GET /api/v1/transactions/{id}` | Keep | Signed amount response. Frontend display uses absolute value and sign color. |
| `PATCH /api/v1/transactions/{id}` | Keep | Request uses positive amount plus type; response uses signed amount. Transfer rows remain immutable. |
| `DELETE /api/v1/transactions/{id}` | Keep | Deletes all rows in a transfer group atomically. Direct fee-row deletion remains blocked. |
| `POST /api/v1/transactions/transfer` | Keep | A same-currency request takes one positive `amount`. A cross-currency request takes positive `from_amount` and `to_amount`; no exchange rate is used or stored. The server derives source-negative and destination-positive rows. The frontend sends `Idempotency-Key` once per form open and disables submit while pending. |
| `GET /api/v1/balances` | Remove | Replaced by `GET /api/v1/accounts/{id}/balance`. |
| `POST /api/v1/balances` | Remove | Replaced by `POST /api/v1/accounts/{id}/balance-adjustments`. |
| `GET /api/v1/balances/{account_id}/latest` | Remove | Replaced by `GET /api/v1/accounts/{id}/balance`. |
| `GET /api/v1/analytics/networth` | Keep | Native balance and IDR balance are returned. Conversion happens once per account. Frontend no change unless response types change. |
| `GET /api/v1/analytics/monthly` | Keep | Jakarta current-month default and date-range utility. Frontend no change. |
| `GET /api/v1/analytics/categories` | Keep | Adjustment and transfer rows excluded. Frontend no change. |
| `GET /api/v1/analytics/accounts` | Keep | Adjustment and transfer rows excluded. Frontend no change. |
| `POST /api/v1/import` | Canonicalize | Remove the trailing-slash alias. BCA PDF remains the only parser. Per-source-row hash. The result includes `warnings`; an overlap warning is non-blocking. Frontend collection calls revert to the canonical no-trailing-slash path. |
| `GET /api/v1/exchange-rate/USD` | Keep | Rate is a Decimal string in JSON. Frontend type changes from number to string. |
| `GET /api/v1/exchange-rate/{from_currency}` | Keep | Rate is a Decimal string. Frontend type changes. |
| `POST /api/v1/exchange-rate/clear-cache` | Keep | Admin-only check becomes explicit; frontend no change. |
| `/docs`, `/redoc`, `/openapi.json` | Production change | Disabled in production. No frontend impact. |

The frontend currently calls collection endpoints with trailing slashes to
avoid a 307 redirect behind nginx. The rewrite removes those aliases and
reverts all collection service calls to canonical no-trailing-slash paths in
the same change.

Verification through nginx uses `curl -i` on the canonical paths:

```text
curl -i http://localhost:8080/api/v1/accounts
curl -i http://localhost:8080/api/v1/transactions
curl -i -X POST http://localhost:8080/api/v1/import
```

Each response must be a normal API response, not HTTP 307.

## 9. Error model

Services raise domain exceptions:

- `NotFoundError`
- `ConflictError`
- `ValidationError`
- `InsufficientFundsError`
- `UnauthenticatedError`
- `ForbiddenError`
- `CsrfError`
- `ExchangeRateUnavailableError`
- `RateLimitedError`

The single exception handler returns:

```json
{
  "error": "Human-readable safe message",
  "code": "DOMAIN_ERROR_CODE",
  "status_code": 400,
  "details": []
}
```

Rules:

- Services never raise `HTTPException`.
- Routers never catch domain exceptions.
- Internal exceptions are logged and return a generic HTTP 500.
- Validation details contain field names and safe constraints, not submitted
  values.
- Authentication failures return a generic unauthenticated response; the
  login endpoint keeps its existing user/password error shape only where
  required by the API contract.
- CSRF failures return HTTP 403 and never reveal whether an Origin or Referer
  check was the specific failure.
- 503 is used only for unavailable required exchange rates.
- 429 is used for rate limiting.

## 10. Security review

The review is based on the current code and the existing business-logic audit.

| Area | Severity | Concrete scenario | Rewrite fix |
|---|---|---|---|
| User isolation | Medium | Import duplicate lookup omits `user_id`; malformed transfer-pair links can bypass ownership checks. | One scoped-query helper adds `user_id` in every financial query. |
| Cookie/JWT lifetime and storage | High | A bearer token stored in localStorage is exfiltrated by XSS and remains usable until expiry. | Use one HttpOnly cookie with `Secure` configurable and `SameSite=Strict`; no refresh token, no localStorage token, and no `/auth/refresh`. The JWT includes `token_version`, and password change increments it. |
| Login brute force | High | An attacker sends unlimited password guesses because login has no login-specific limit. | Login failure limit and backoff. |
| Admin key comparison | Low | A remote timing difference can reveal parts of the admin key. | `hmac.compare_digest`. |
| Registration exposure | Medium | The registration endpoint is public but protected by a header. A leaked key allows account creation. | Keep admin-only, constant-time key check, remove public docs in production. |
| Real client IP behind nginx | Medium | SlowAPI reads nginx's socket IP, so all proxied login attempts share one IP limit; an attacker can evade or exhaust it. | Configure trusted proxy and real-client-IP extraction. |
| Import file type and size | High | A direct API client sends an unlimited PDF or a malformed PDF, consuming memory/CPU. | Content type + magic bytes, 10 MB limit, page/word limits, parser timeout. |
| Error messages | Medium | A route-specific HTTP detail or validation message exposes internals or submitted values. | Domain exceptions and safe generic messages. |
| Public docs in production | Medium | `/docs`, `/redoc`, and `/openapi.json` expose routes and schema. | Disable docs and OpenAPI in production. |
| nginx security headers | Medium | Missing CSP, HSTS, frame, MIME, referrer, and permissions headers weaken browser defenses. | Add explicit security headers and HSTS for HTTPS deployments. |
| Input ranges | High | Huge amounts exceed Numeric(18,2), negative expenses increase balances, and oversized strings reach the database. | Pydantic bounds, Decimal range checks, max string lengths, date-range validation, service re-check. |
| Dependency health | High | The earlier audit used Python 3.14 and may have included development packages, so it is not authoritative for the production runtime. | Recreate the local `.venv`, run `uv audit --locked --python-version 3.12 --no-dev`, and triage each advisory by runtime reachability. Replace python-jose with PyJWT. |

The rewrite fixes user isolation, login rate limiting, constant-time admin-key
comparison, import limits, safe errors, production docs exposure, nginx
headers, input ranges, and dependency checks by design. Cookie auth is the
chosen storage model.

### CSRF assessment

The auth cookie is HttpOnly, `Secure` configurable, and `SameSite=Strict`.
It has a 7-day lifetime with no sliding renewal. `COOKIE_SECURE` defaults to
false for local HTTP development and must be true behind HTTPS. The cookie
contains one JWT with `sub` and `token_version`.

The JWT's `token_version` is compared with `users.token_version` on every
authenticated request. Password change increments `users.token_version`,
invalidating existing cookies immediately. Logout clears the cookie; it does
not need a server-side denylist.
The nginx same-origin proxy serves the frontend and `/api` on one origin, so
the browser sends the cookie to API requests without a cross-origin credential
flow. `SameSite=Strict` blocks cross-site requests from carrying the cookie.
For defense in depth, unsafe methods validate the `Origin` header against
every allowed origin in configuration and reject missing or mismatched origins.
The API does not use GET for mutations.

The login endpoint is a CSRF-sensitive cookie-setting endpoint. It validates
the Origin against the configured allowed-origin list and remains rate limited.
`LOGIN_RATE_LIMIT` defaults to `10/minute` and can be set in `backend/.env`.
The limit is keyed by the client IP and normalized username, independently of
the account/session cookie. In the Compose deployment, nginx overwrites
`X-Forwarded-For` with the connecting client's address; the backend is not
published outside the Compose network.

The cookie's HttpOnly flag prevents JavaScript from reading the token, but it
does not prevent same-origin XSS from issuing requests. CSP and the existing
nginx security-header work remain required.

### Dependency audit and local environment

The dependency audit is a manual Stage 2 prerequisite, not a Stage 1
implementation:

```text
uv lock --check --python 3.12
uv audit --locked --python-version 3.12 --no-dev
```

The local `.venv` must be recreated with Python 3.12 before this audit,
because the current `.venv` may point to a removed interpreter. The audit
must be triaged by runtime reachability: parser/PDF dependencies, JWT
dependencies, HTTP client dependencies, and server dependencies are assessed
for the code paths they actually execute. The earlier Python 3.14 audit is
not reused as the production triage result.

## 11. DRY map

| Current duplication | Single replacement |
|---|---|
| `user_id` filters repeated in routes and parser | `core/query.scoped_query` |
| Balance formula in routes, analytics, parser, and service | `services/ledger.account_balance` |
| Exchange provider/cache/conversion in route and analytics | `services/exchange_rate` |
| Pagination in accounts, transactions, and account transaction lists | `core/query.paginate` |
| Month/date ranges in analytics and parser | `core/time` |
| Decimal declarations in models and schemas | `core/money.Money` |
| `HTTPException` construction in routes | `core/errors` domain exceptions |
| Duplicate trailing-slash routes | Canonical routes only |
| `TransferPair + direction + fee_transaction_id` | Signed rows plus `transfer_group_id` |
| Empty parser registry | Direct BCA parser |
| `SECRET_KEY`, `REGISTRATION_MODE`, unused app config | Removed config fields |
| Old balance route/formula duplication | Account balance-adjustment and current-balance routes over `services/ledger.account_balance` |
| Transfer exchange-rate logic and stale confirmation | No exchange rate in transfer service |

## 12. Migration plan

### 12.1 Preconditions

1. Create a verified backup of the real database.
2. Copy the backup to a temporary database path.
3. Confirm that the dev branch contains the transfer and USD fixes from PR
   #33 and PR #34. The migration does not run before those fixes are on dev.
4. Run the migration only against the temporary copy.
5. Run `backend/scripts/verify_ledger_migration.py`.
6. Restore from backup if any account mismatch is found.

The verifier refuses `finku.db` and `/data` paths. The migration never touches
real data or a production volume during development.

For a verified backup, `scripts/migrate-copy.ps1 -BackupPath <backup-file>
-UsdRate <rate>` copies the backup to a uniquely named temporary database,
runs `uv run alembic upgrade head` against only that copy, and invokes
`backend/scripts/verify_ledger_migration.py` with the original backup and
migrated copy. The verifier prints the per-account native/IDR reconciliation
table. The script refuses a source named `finku.db` and any source or copy
under a `data` directory. It must not be run against real data during
development.

### 12.2 Preflight checks

Before changing schema or data:

1. Count rows where `original_amount IS NOT NULL` or
   `original_currency IS NOT NULL`. Report this count as
   `original_metadata_rows`.
2. Query active accounts for duplicate `(user_id, name, currency)` groups.
   Report the duplicate count and resolve each duplicate by suffixing the later
   account name with `(2)`, `(3)`, and so on.
3. Capture the old current balance for every account using the old snapshot +
   transaction-cutoff logic.
4. For USD accounts, capture both:
   - the native old balance
   - the old IDR value calculated independently from the native balance and
     the rate used by the old net-worth conversion

   The USD check does not trust only the previously displayed number.
5. Check transfer-pair integrity and report any malformed or cross-user pair.
6. Check active-account duplicate resolution and all required indexes before
   applying the migration.
7. Report INCOME rows whose note looks like a balance entry, including
   `Saldo` and `Saldo bulanan`, as candidates for conversion to ADJUSTMENT.
   This report is informational. Conversion is optional and requires explicit
   user confirmation; the migration never converts these rows automatically.

### 12.3 Data transformation

For each account:

1. Sign existing transaction amounts:
   - `INCOME`: positive
   - `EXPENSE`: negative
   - source transfer: negative
   - destination transfer: positive
   - fee: negative expense
2. Sum the signed existing transaction amounts.
3. Create one opening ADJUSTMENT for the account at the account's first
   transaction date:

   ```text
   opening_adjustment =
     old_current_balance - sum(signed_existing_transactions)
   ```

   The date is `MIN(transactions.date)` for that account. The amount is the
   old current balance minus all signed transaction effects. If the adjustment
   is zero, no row is created. The opening adjustment is excluded from
   income/expense analytics.

   This date prevents a flat-zero historical period followed by a jump:
   the opening balance is placed at the account's first transaction date,
   and later rows continue from it.

   If the account has no transactions, create an opening ADJUSTMENT at the
   account creation date in Asia/Jakarta. The amount is the old current
   balance (normally zero). This row uses `source=MIGRATION` and category
   `ADJUSTMENT`.

   Every opening row uses `source=MIGRATION` and category `ADJUSTMENT`.
4. Assign one `transfer_group_id` to each old transfer pair. The source row
   receives a negative signed amount, the destination row receives a positive
   signed amount, and a fee row receives a negative EXPENSE amount.
5. For each row with original metadata:
   - append `Original: <amount> <currency>` to `note`
   - if only one field exists, append the available field
   - preserve the metadata suffix when truncating a note to 255 characters
   - report the migrated row count
6. Drop existing `ref_id` values. Old hashes cannot match the new
   account/date/type/amount/description/running-balance identity. Manual
   requests use `Idempotency-Key`.
7. Drop the old `balances` table after the verified backup. The old snapshot
   rows are not migrated to a separate audit table.
8. Remove old transfer-pair, direction, and fee-link fields.
9. Apply DB CHECK constraints:
   - `amount != 0`
   - `INCOME` requires `amount > 0`
   - `EXPENSE` requires `amount < 0`
   - `ADJUSTMENT` and `TRANSFER` may be positive or negative
10. Apply the partial unique account index and the separate dedup indexes.

The migration uses Alembic batch mode for every SQLite table change.

### 12.4 Verification

`backend/scripts/verify_ledger_migration.py` accepts:

```text
--before-db <temporary copy of old database>
--after-db <temporary copy after migration>
```

It prints:

```text
account_id | account_name | old_native | new_native | old_idr | new_idr | result
```

For IDR accounts, `old_idr` and `new_idr` equal the native value. For USD
accounts, the verifier independently calculates old and new IDR values from
the native balance and the captured rate. It does not rely only on a previously
displayed number.

The verifier exits with status 1 if:

- an account is missing after migration
- old and new native balances differ at the cent
- old and new IDR values differ at the cent
- a USD account lacks a usable captured rate for verification
- required old/new schema data is missing
- `original_metadata_rows` does not match the count reported by migration
- duplicate active-account resolution was incomplete

The verifier is not a tautology. It independently reads the before and after
databases and checks:

- row counts for accounts and transactions
- total INCOME
- total absolute EXPENSE
- net transfer balance, with source rows negative and destination rows positive
- every `transfer_group_id` has exactly the target invariant
- every opening ADJUSTMENT independently recomputed as
  `old snapshot - signed effects of transactions counted before the old cutoff`
- a large opening adjustment without a real snapshot is flagged for review

The verifier prints a per-account before/after table, including native and IDR
values for USD accounts, and exits 1 on any independent mismatch.

The verifier has been exercised against temporary databases for both matching
and mismatching paths. It performs these independent checks and prints native
and IDR values for USD accounts.

### 12.5 Per-account reconciliation

After the migration verifier passes, the user records the real bank balance
once for every account through
`POST /api/v1/accounts/{id}/balance-adjustments`.

The endpoint:

1. Reads the current ledger balance.
2. Creates one ADJUSTMENT equal to `reported_balance - current_balance`.
3. Stores the reason in `note` and the creation time in `created_at`.

This reconciliation is required because the old balances came from the old
snapshot logic and may not reflect the real bank balance after the migration.
For USD accounts, the user enters the native bank balance. The current-balance
endpoint returns native currency and amount; net worth converts that native
balance to IDR once.

The migration is not complete until this per-account reconciliation is
performed and the current balance matches the real bank balance.

### 12.6 Rollback

If migration or verification fails:

1. Stop the backend.
2. Restore the verified backup to the database volume or local database path.
3. Re-run the pre-migration health check.
4. Start the backend on the restored schema.

No migration is considered successful until the verifier prints a match for
every account and the user completes the per-account reconciliation.

The migration downgrade is unsupported. `alembic downgrade` must not be used
as the production rollback path because it does not independently prove that
all data and account balances were restored. Rollback is restore from the
verified backup.

This branch must not be merged or deployed before step 3 passes the step 3 exit
criteria in `backend-ledger-migration`. In particular, every skipped module
must be re-enabled or replaced by an equivalent test, and the live
characterization cases for BCA -> Cash 400,000, USD display/net worth, and
negative-expense rejection must pass.

## 13. Out of scope

- Mandiri, Jago, Seabank, CSV, and other parser expansion
- PWA offline UX
- PostgreSQL migration
- Multi-replica SQLite deployment
- Visual redesign
- Public self-registration
- Public production Swagger/OpenAPI
- A compatibility shim for old route aliases or old data-model fields
- A compatibility shim for the old balance endpoints or `/auth/refresh`
- A generic repository/unit-of-work abstraction
- A separate `transfer_groups` table
- Transfer exchange-rate lookup, stale confirmation, or rate persistence

## 14. Open questions for approval

No open questions remain in this design.
