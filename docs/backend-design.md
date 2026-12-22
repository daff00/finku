# Backend Rewrite Design

Status: Stage 1 design only. No application code has been changed.

This document evaluates the proposed backend rewrite. It is a decision record,
not an implementation authorization. Stage 2 starts only after explicit
approval.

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
- Keep an audit-only balance-record table because it preserves bank-reported
  balance evidence. It does not participate in balance calculation.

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
    balance_record.py
  schemas/
    auth.py
    account.py
    transaction.py
    balance.py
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
    balances.py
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
cash-flow summaries.

## 4. Data model

### 4.1 Tables

#### users

- `id` integer primary key
- `username` string(50), non-null, unique
- `password_hash` string(255), non-null
- `display_name` string(100), non-null
- `is_active` boolean, non-null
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
- `(user_id, name, currency)` unique for active accounts

#### transactions

- `id` integer primary key
- `user_id` foreign key to `users.id`, non-null
- `account_id` foreign key to `accounts.id`, non-null
- `date` SQL `DATE`, non-null
- `amount` `Numeric(18,2)`, signed, non-null
- `type` enum (`INCOME`, `EXPENSE`, `TRANSFER`, `ADJUSTMENT`)
- `category` enum, non-null
- `note` string(255), non-null
- `source` enum (`MANUAL`, `PDF`), non-null
- `currency` enum (`IDR`, `USD`), non-null
- `transfer_group_id` string(36), nullable
- `idempotency_key` string(64), nullable
- `source_row_hash` string(64), nullable
- `rate_applied` `Numeric(18,8)`, nullable
- `rate_fetched_at` UTC timestamp, nullable
- `rate_is_stale` boolean, nullable
- `created_at` UTC timestamp, non-null
- `updated_at` UTC timestamp, non-null

Constraints and indexes:

- `amount != 0`
- `idempotency_key` is unique per `(user_id, idempotency_key)`
- `source_row_hash` is unique per `(user_id, source_row_hash)`
- `transfer_group_id` is required for `TRANSFER` rows
- `(user_id, account_id, date)` index
- `(user_id, type, date)` index
- `(transfer_group_id)` index
- `(user_id, idempotency_key)` unique index
- `(user_id, source_row_hash)` unique index

No `ref_id`, `direction`, `original_amount`, or `original_currency` fields
remain. `ref_id` was a business-event hash and caused legitimate duplicate
manual entries to be rejected. `original_*` fields did not have an enforced
conversion contract and were not used by reports.

#### balance_records

This is an audit-only table. It is not a balance calculation source.

- `id` integer primary key
- `user_id` foreign key to `users.id`, non-null
- `account_id` foreign key to `accounts.id`, non-null
- `reported_balance` `Numeric(18,2)`, non-null
- `recorded_at` UTC timestamp, non-null
- `adjustment_transaction_id` foreign key to `transactions.id`, nullable
- `created_at` UTC timestamp, non-null

Indexes:

- `(user_id, account_id, recorded_at, id)`

`POST /balances` writes a `balance_records` row and creates an `ADJUSTMENT`
transaction equal to `reported_balance - account_balance(...)`. The audit row
is evidence of the bank-reported value; the adjustment is the ledger effect.

#### Removed tables

- `transfer_pairs` is removed.
- `balances` is renamed to `balance_records`; its rows are audit-only.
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

The only reason to retain a `transfer_groups` table would be to store source,
destination, and rate metadata as separate fields. The current design does
not need that table: account IDs and signed amounts identify the legs, and
rate metadata is stored on the transaction rows in the group.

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
    replace: tuple[Transaction | None, Transaction | None] | None = None,
) -> Decimal:
    ...
```

Behavior:

1. Use `scoped_query(db, Transaction, user_id)` so the user predicate is added
   in one place.
2. Filter by `account_id`.
3. If `as_of` is set, include rows with `date <= as_of`.
4. Sum signed `amount` values.
5. If `replace` is set, remove the old row's signed amount and add the proposed
   row's signed amount.
6. Quantize to cents.

`account_balance` is used by:

- latest-balance display
- transaction and transfer validation
- net-worth analytics
- account balance adjustment

No snapshot is consulted. No epoch baseline is created.

`balance_records` remains audit-only. A bank-reported balance is converted to
an adjustment using the same `account_balance` function:

```text
adjustment_amount = reported_balance - account_balance(...)
```

The adjustment is excluded from income and expense analytics.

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
- Cross-currency transfer creation requires an available rate. A stale rate
  requires explicit user confirmation. The applied rate, fetch time, and stale
  status are persisted on the transfer rows.

## 8. API contract decisions

The current contract is frozen in `docs/contract/openapi-before.json`.

| Current endpoint | Decision | Target contract and frontend impact |
|---|---|---|
| `GET /` | Keep | No change. |
| `GET /health` | Keep | No change. |
| `POST /api/v1/auth/register` | Keep | Admin key comparison becomes constant-time. Frontend no change. |
| `POST /api/v1/auth/login` | Keep | Login-specific rate limit. Frontend no change unless auth storage is changed. |
| `POST /api/v1/auth/logout` | Keep | Stateless logout remains. |
| `POST /api/v1/auth/refresh` | Keep | Shorter access-token lifetime is a security decision; frontend may need refresh handling. |
| `GET /api/v1/auth/me` | Keep | No change. |
| `PATCH /api/v1/auth/me` | Keep | No change. |
| `POST /api/v1/auth/change-password` | Keep | No change. |
| `GET /api/v1/accounts` | Keep | Canonical route only; no trailing-slash alias. |
| `POST /api/v1/accounts` | Keep | No epoch baseline; response unchanged. |
| `GET /api/v1/accounts/{id}` | Keep | No change. |
| `GET /api/v1/accounts/{id}/transactions` | Keep | Uses shared pagination. |
| `PATCH /api/v1/accounts/{id}` | Keep | No change. |
| `DELETE /api/v1/accounts/{id}` | Keep | Idempotent behavior remains. |
| `GET /api/v1/transactions/` | Canonicalize | Use `GET /api/v1/transactions`; remove trailing-slash alias. Frontend service already uses the canonical path. |
| `POST /api/v1/transactions/` | Canonicalize | Use `POST /api/v1/transactions`. Manual entry is never blocked by business-hash duplicates. Optional `Idempotency-Key` header controls retry safety. Signed amount response. Frontend amount handling changes. |
| `GET /api/v1/transactions/{id}` | Keep | Signed amount response. |
| `PATCH /api/v1/transactions/{id}` | Keep | Signed amount response; transfer rows are immutable. |
| `DELETE /api/v1/transactions/{id}` | Keep | Deletes all rows in a transfer group atomically. Direct fee-row deletion remains blocked. |
| `POST /api/v1/transactions/transfer` | Keep | Returns source, destination, and fee rows. Removes `direction`; adds `transfer_group_id`. Signed amounts. Frontend transfer result handling changes. |
| `GET /api/v1/balances` | Keep | Audit-only list of bank-reported balances. It no longer participates in calculation. Frontend no change for list consumers. |
| `POST /api/v1/balances` | Keep | Writes a balance record and an adjustment transaction equal to the difference. Frontend response semantics change; it must understand the adjustment. |
| `GET /api/v1/balances/{account_id}/latest` | Keep | Returns current ledger balance, not a snapshot. Response shape becomes `CurrentBalanceOut`; frontend type/service changes. |
| `GET /api/v1/analytics/networth` | Keep | Native balance and IDR balance are returned. Conversion happens once per account. Frontend no change unless response types change. |
| `GET /api/v1/analytics/monthly` | Keep | Jakarta current-month default and date-range utility. Frontend no change. |
| `GET /api/v1/analytics/categories` | Keep | Adjustment and transfer rows excluded. Frontend no change. |
| `GET /api/v1/analytics/accounts` | Keep | Adjustment and transfer rows excluded. Frontend no change. |
| `POST /api/v1/import/` | Canonicalize | Use `POST /api/v1/import`. BCA PDF remains the only parser. Per-source-row hash. Frontend path unchanged if it already uses canonical path. |
| `GET /api/v1/exchange-rate/USD` | Keep | Rate is a Decimal string in JSON. Frontend type changes from number to string. |
| `GET /api/v1/exchange-rate/{from_currency}` | Keep | Rate is a Decimal string. Frontend type changes. |
| `POST /api/v1/exchange-rate/clear-cache` | Keep | Admin-only check becomes explicit; frontend no change. |
| `/docs`, `/redoc`, `/openapi.json` | Production change | Disabled in production. No frontend impact. |

The old `/api/v1/transactions/` and `/api/v1/import/` trailing-slash aliases
are removed. The frontend services are checked and adjusted only if they rely
on those aliases.

## 9. Error model

Services raise domain exceptions:

- `NotFoundError`
- `ConflictError`
- `ValidationError`
- `InsufficientFundsError`
- `ForbiddenError`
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
- 503 is used only for unavailable required exchange rates.
- 429 is used for rate limiting.

## 10. Security review

The review is based on the current code and the existing business-logic audit.

| Area | Severity | Concrete scenario | Rewrite fix |
|---|---|---|---|
| User isolation | Medium | Import duplicate lookup omits `user_id`; malformed transfer-pair links can bypass ownership checks. | One scoped-query helper adds `user_id` in every financial query. |
| JWT lifetime and storage | High | A seven-day bearer token stored in localStorage is exfiltrated by XSS and remains usable for a week. | Short-lived access token and explicit auth-storage decision. The preferred design is HttpOnly cookie refresh; this remains an open question. |
| Login brute force | High | An attacker sends unlimited password guesses because login has no login-specific limit. | Login failure limit and backoff. |
| Admin key comparison | Low | A remote timing difference can reveal parts of the admin key. | `hmac.compare_digest`. |
| Registration exposure | Medium | The registration endpoint is public but protected by a header. A leaked key allows account creation. | Keep admin-only, constant-time key check, remove public docs in production. |
| Real client IP behind nginx | Medium | SlowAPI reads nginx's socket IP, so all proxied login attempts share one IP limit; an attacker can evade or exhaust it. | Configure trusted proxy and real-client-IP extraction. |
| Import file type and size | High | A direct API client sends an unlimited PDF or a malformed PDF, consuming memory/CPU. | Content type + magic bytes, 10 MB limit, page/word limits, parser timeout. |
| Error messages | Medium | A route-specific HTTP detail or validation message exposes internals or submitted values. | Domain exceptions and safe generic messages. |
| Public docs in production | Medium | `/docs`, `/redoc`, and `/openapi.json` expose routes and schema. | Disable docs and OpenAPI in production. |
| nginx security headers | Medium | Missing CSP, HSTS, frame, MIME, referrer, and permissions headers weaken browser defenses. | Add explicit security headers and HSTS for HTTPS deployments. |
| Input ranges | High | Huge amounts exceed Numeric(18,2), negative expenses increase balances, and oversized strings reach the database. | Pydantic bounds, Decimal range checks, max string lengths, date-range validation, service re-check. |
| Dependency health | High | `uv audit --locked --python-version 3.14` found 88 known vulnerabilities and one adverse project status in 80 packages. The main exposures include Pillow 12.3.0 (62 advisories), python-jose 3.5.0 (algorithm-confusion guard bypass), urllib3 2.7.0, httpx2 2.10.0, pyasn1 0.6.4, certifi, dnspython, mako, and ecdsa; `rsa` is archived. | Lockfile checks, dependency upgrades, and `uv audit` in CI/manual release checks. |

The rewrite fixes user isolation, login rate limiting, constant-time admin-key
comparison, import limits, safe errors, production docs exposure, nginx
headers, input ranges, and dependency checks by design. JWT storage remains a
decision requiring approval.

Dependency audit is a manual check result, not a Stage 2 implementation:

- `uv lock --check` passed.
- `uv audit --locked --python-version 3.14` failed with 88 known
  vulnerabilities and one adverse status.
- The audit output was not used to change dependencies during Stage 1.

## 11. DRY map

| Current duplication | Single replacement |
|---|---|
| `user_id` filters repeated in routes and parser | `core/query.scoped_query` |
| Balance formula in routes, analytics, parser, and service | `services/ledger.account_balance` |
| Exchange provider/cache/conversion in route and analytics | `services/exchange_rate` |
| Pagination in accounts, transactions, and balances | `core/query.paginate` |
| Month/date ranges in analytics and parser | `core/time` |
| Decimal declarations in models and schemas | `core/money.Money` |
| `HTTPException` construction in routes | `core/errors` domain exceptions |
| Duplicate trailing-slash routes | Canonical routes only |
| `TransferPair + direction + fee_transaction_id` | Signed rows plus `transfer_group_id` |
| Empty parser registry | Direct BCA parser |
| `SECRET_KEY`, `REGISTRATION_MODE`, unused app config | Removed config fields |

## 12. Migration plan

### 12.1 Preconditions

1. Create a verified backup of the real database.
2. Copy the backup to a temporary database path.
3. Run the migration only against the copy.
4. Run `backend/scripts/verify_ledger_migration.py`.
5. Restore from backup if any account mismatch is found.

The verifier refuses `finku.db` and `/data` paths.

### 12.2 Data transformation

For each account:

1. Compute the old current balance using the current snapshot + transaction
   cutoff logic.
2. Sign existing transaction amounts:
   - `INCOME`: positive
   - `EXPENSE`: negative
   - `TRANSFER OUT`: negative
   - `TRANSFER IN`: positive
   - fee: negative expense
3. Sum the signed existing transaction amounts.
4. Create one `ADJUSTMENT` amount:

   ```text
   old_current_balance - sum(signed_existing_transactions)
   ```

   If the adjustment is zero, no adjustment row is created.
5. Migrate `transfer_pairs` to one `transfer_group_id` per pair.
6. Remove `direction`, `fee_transaction_id`, and `TransferPair`.
7. Preserve non-epoch `balances` rows in `balance_records`.
8. Drop epoch baseline rows.
9. Convert import `ref_id` values to `source_row_hash`.
10. Drop manual `ref_id` values; manual requests use optional
    `Idempotency-Key`.

The migration uses Alembic batch mode for every SQLite table change.

### 12.3 Verification

`backend/scripts/verify_ledger_migration.py` accepts:

```text
--before-db <temporary copy of old database>
--after-db <temporary copy after migration>
```

It prints:

```text
account_id | account_name | old_balance | new_balance | result
```

It exits with status 1 if:

- an account is missing after migration
- old and new balances differ at the cent
- required old/new schema data is missing

The verifier has been exercised against temporary databases for both matching
and mismatching paths.

### 12.4 Rollback

If migration or verification fails:

1. Stop the backend.
2. Restore the verified backup to the database volume or local database path.
3. Re-run the pre-migration health check.
4. Start the backend on the restored schema.

No migration is considered successful until the verifier prints a match for
every account.

## 13. Out of scope

- Mandiri, Jago, Seabank, CSV, and other parser expansion
- PWA offline UX
- PostgreSQL migration
- Multi-replica SQLite deployment
- Visual redesign
- Public self-registration
- Public production Swagger/OpenAPI
- A compatibility shim for old route aliases or old data-model fields
- A generic repository/unit-of-work abstraction
- A separate `transfer_groups` table

## 14. Open questions for approval

1. Should the rewrite keep `POST /balances` and `GET /balances` as audit
   endpoints, or should they be renamed to account balance-adjustment
   endpoints?
2. Should signed transaction amounts be exposed in API responses, or should
   the API remain positive amount plus type while the database stores signed
   amounts?
3. Should JWT use short-lived access tokens with HttpOnly cookie refresh, or
   should the existing Bearer/localStorage flow remain?
4. Is the audit-only `balance_records` table accepted, or should historical
   snapshots be discarded after migration?
5. Is the target `transfer_group_id` model accepted, including signed amounts
   and no `direction` field?
6. Is the removal of `original_amount` and `original_currency` accepted?
7. Should stale exchange rates require explicit confirmation for cross-currency
   transfers, or should stale rates be rejected?
8. Should the existing `GET /balances/{account_id}/latest` response shape
   remain `BalanceOut`, or should it become `CurrentBalanceOut`?
