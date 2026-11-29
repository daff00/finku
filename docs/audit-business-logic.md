# Business-Logic Audit

**Scope:** Backend and frontend money flows inspected on 2026-11-29. Part A's balance fix is implemented separately; this report records remaining audit findings and proposals only. No Part B fixes or financial-data changes were made.

## Balance-path inventory

| Path | Transfer handling | Result |
|---|---|---|
| `backend/app/services/balances.py::compute_current_balance` | Signs incoming/outgoing legs by direction; can infer legacy null direction from `TransferPair` | Shared source of account-balance effects, using user/account filters and the WIB snapshot-date cutoff |
| `backend/app/api/routes/transactions.py::create_transaction`, `create_transfer`, and `update_transaction` | Validation uses the shared calculation; transfer creation checks the source balance and fee outflow | No separate balance formula; historical-edit validation has the issue described below |
| `backend/app/api/routes/balances.py::get_latest_balance` | Uses the shared calculation | Returns the latest snapshot metadata with the live-computed amount |
| `backend/app/api/routes/analytics.py::get_net_worth` | Uses the shared calculation for both legs | Converts each account's native current balance to IDR once before aggregation |
| `backend/app/parsers/base_parser.py::BaseParser.save_to_db` | Uses the shared calculation to create its post-import checkpoint | The BCA parser still does not recognize own-account transfers or reconcile the PDF's running balance (see finding below) |
| `frontend/src/pages/dashboard/index.tsx`, `components/dashboard/AccountGrid.tsx`, and `NetWorthCard.tsx` | Do not calculate balance effects; consume `/analytics/networth` values | Transfer correctness is inherited from the backend response |
| `frontend/src/lib/finance.ts::getCategoryTotals` | Filters to `EXPENSE`, so transfers are excluded | Computes spending-category presentation only; it is not an account-balance/net-worth calculation |
| `backend/app/api/routes/analytics.py::get_monthly_summary`, `get_category_breakdown`, and `get_spending_by_account` | Filter to `INCOME` or `EXPENSE`, excluding transfer legs | Transfer amounts are not shown as income or spending; fee rows are `EXPENSE` and are included |
| `backend/app/api/routes/balances.py::list_balances` | Not applicable | Lists stored snapshots; it does not calculate the live balance |

### Snapshot boundary rule

Transactions are date-only; snapshots have timestamps. The snapshot timestamp is therefore converted to its WIB (UTC+7) calendar date (naive database timestamps are treated as UTC), and only transactions with a later date affect the balance. Before-day and same-day transactions are excluded because their ordering relative to a snapshot cannot be known. The UI warns but does not block when an entry is on or before that cutoff.

### Transfer direction data check

The read-only query against `backend/finku.db` found **0 `TRANSFER` transaction rows with `direction IS NULL`**. No database rows were changed.

## Findings

### 1. Opening balances entered as income contaminate cash-flow analytics

- **Severity:** Medium
- **Location:** `backend/app/api/routes/transactions.py::create_transaction`; `backend/app/api/routes/analytics.py::get_monthly_summary`, `get_category_breakdown`; `frontend/src/components/transactions/AddTransactionSheet.tsx`
- **Scenario:** A user records a starting balance as an `INCOME` transaction with note `Saldo`. It correctly increases the account's live balance, but is also reported as salary/other income and increases monthly savings and income-based insights.
- **Suggested fix (M):** Add an explicit opening-balance action and account-level balance-adjustment flow that writes an auditable `Balance` checkpoint, not an `INCOME` transaction. Label the reason and effective date separately from cash-flow events. Provide an explicit, reviewed migration/reclassification path for existing `Saldo` rows; do not infer or rewrite them automatically.

### 2. Negative or zero transaction/transfer amounts are not rejected consistently

- **Severity:** High
- **Location:** `backend/app/schemas/schemas.py::TransactionCreate`, `TransferCreate`; `backend/app/api/routes/transactions.py::create_transaction`, `create_transfer`, `update_transaction`
- **Scenario:** An API client submits a negative `EXPENSE`; the insufficient-funds check compares that negative value to the available balance and accepts it, while the balance calculation subtracts a negative amount and increases the account. A negative transfer amount or fee can also reduce or bypass the source outflow check. The current UI disallows a negative sign, but the API is the enforcement boundary.
- **Suggested fix (S):** Enforce strictly positive transaction and transfer leg amounts and non-negative fees in request schemas, and repeat any cross-field constraints at the route/service boundary. Cover create, update, and transfer inputs with API tests.

### 3. Historical transaction edits can use the wrong available balance

- **Severity:** Medium
- **Location:** `backend/app/api/routes/transactions.py::update_transaction`
- **Scenario:** An expense dated on/before the latest snapshot is excluded from the current balance. If it is edited to a date after the snapshot, the update validation still adds its old amount back to the computed balance as though its old effect had been counted. A sufficiently large new expense can then pass validation despite insufficient funds. Editing/deleting older entries can also alter historical analytics while leaving the snapshot-based current balance unchanged.
- **Suggested fix (M):** Validate using the difference between the old and proposed signed effects, applying the snapshot cutoff independently to both dates. For an edit/delete whose old or new date is at/before the cutoff, explain that the current balance will not be recalculated from it and require an explicit confirmation or a new balance checkpoint when the user intends to correct the present-day balance.

### 4. A linked transfer fee can be edited as an ordinary expense

- **Severity:** Medium
- **Location:** `backend/app/api/routes/transactions.py::update_transaction`, `delete_transaction`; `TransferPair.fee_transaction_id` in `backend/app/models/models.py`
- **Scenario:** Transfer legs cannot be edited directly, and a linked fee cannot be deleted directly, but the fee is stored as an `EXPENSE`. A PATCH can change its amount, date, or type without updating/validating the parent transfer. This can leave the fee link pointing at an unrelated event or change the transfer's true total outflow.
- **Suggested fix (M):** Detect fee-linked rows before allowing edits and either reject direct edits (matching the deletion rule) or provide an atomic parent-transfer update that adjusts the linked fee and revalidates source funds.

### 5. Deterministic manual-entry hashes reject legitimate repeated purchases

- **Severity:** Medium
- **Location:** `backend/app/api/routes/transactions.py::make_ref_id`, `create_transaction`, `make_transfer_ref_id`, `create_transfer`; `backend/app/parsers/base_parser.py::BaseParser.make_ref_id`, `save_to_db`
- **Scenario:** Two legitimate purchases on one account with the same date, amount, and note produce the same manual `ref_id`; the second returns 409. Two otherwise-identical transfers are likewise indistinguishable. Import hashes also omit transaction type, so equal-date/equal-amount/equal-description rows can collide even when their debit/credit meaning differs.
- **Suggested fix (M):** Separate retry idempotency from business-event equality. Give manual requests a client-generated idempotency key and reject only retries with that key. For imports, retain stable statement/file-level re-import detection but include transaction direction/type and a deterministic occurrence index so repeated identical rows in one statement remain distinct.

### 6. “Current month” can differ across Indonesia midnight and month boundaries

- **Severity:** Medium
- **Location:** `backend/app/api/routes/analytics.py::get_monthly_summary`, `get_category_breakdown`, `get_spending_by_account`; `backend/app/parsers/bca_pdf.py::BcaPdfParser._extract_period`; `frontend/src/pages/analytics/index.tsx` (initial `selectedMonth`)
- **Scenario:** Backend current-month defaults and the BCA parser fallback use naive `datetime.now()`, which follows the server/container timezone. The Analytics page initializes its month from `toISOString()` (UTC), while Dashboard uses browser-local date. Shortly after midnight WIB on the first of a month, the browser, API, and parser can select different months.
- **Suggested fix (S):** Define Asia/Jakarta as the business timezone for current-date/month decisions, using an explicit timezone-aware clock on the backend and local calendar-date construction on the frontend. Keep stored instants UTC and retain date-only transaction values for statement dates.

### 7. Floating-point conversions and implicit rounding can lose monetary precision

- **Severity:** Medium
- **Location:** `frontend/src/components/transactions/AddTransactionSheet.tsx::parseAmount`, transfer conversion in `handleSubmit`; `frontend/src/components/transactions/EditTransactionSheet.tsx::parseAmount`; `frontend/src/lib/formatters.ts::formatIDR`, `formatIDRShort`; `frontend/src/pages/analytics/index.tsx`; `backend/app/api/routes/exchange_rate.py::_fetch_exchange_rate`; `backend/app/api/routes/analytics.py::convert_value_to_base_currency`
- **Scenario:** An amount near the upper range of `Numeric(18,2)` or a cross-currency conversion with fractional values is parsed/multiplied/divided as binary floating point in the browser. `Number` cannot exactly represent every cent value or every 16-digit integer. The exchange-rate provider's JSON number is also converted to Python `float` before being wrapped as `Decimal`. Monthly USD flow conversion rounds each transaction to two decimals before summing, so its total can differ from converting the net amount once.
- **Suggested fix (M):** Keep editable and computed monetary values as decimal strings; use decimal arithmetic for cross-currency operations, parse exchange-rate JSON into `Decimal`, and explicitly choose whether/reporting conversions round per event or after aggregation. Convert to `number` only for chart coordinates or non-monetary percentages, with safe bounds.

### 8. Cross-currency transfer rate can silently default to 1 and is not auditable

- **Severity:** High
- **Location:** `frontend/src/components/transactions/AddTransactionSheet.tsx::handleSubmit`; `backend/app/schemas/schemas.py::TransferCreate`; `backend/app/api/routes/transactions.py::create_transfer`
- **Scenario:** If the exchange-rate query and currency context have no rate, the UI uses `?? 1` and can create, for example, a USD 20 to IDR 20 transfer. If a stale rate is available it is silently used in the form. The API accepts caller-supplied `from_amount`/`to_amount` without validating them against `rate_applied`, and the rate is not stored on the transfer pair or transactions, so the applied conversion cannot later be explained.
- **Suggested fix (M):** Never substitute a rate of 1 for a cross-currency transfer. Require an available rate or a deliberate manual-rate confirmation; calculate using decimal arithmetic; validate the two amounts and rate together; persist the applied rate, timestamp, and stale/manual status for audit. Show stale-rate status next to the transfer form.

### 9. `original_amount` metadata has no enforced conversion contract

- **Severity:** Medium
- **Location:** `backend/app/schemas/schemas.py::TransactionCreate`, `TransactionUpdate`; `backend/app/api/routes/transactions.py::create_transaction`; `backend/app/api/routes/analytics.py::convert_value_to_base_currency`
- **Scenario:** API clients can supply `original_amount` without `original_currency`, or claim an original currency while `amount`/`currency` use a different interpretation. Analytics uses `amount` and `currency` and ignores original fields, so inconsistent metadata is not reconciled and can be mistaken for an amount already converted (or not converted).
- **Suggested fix (S):** Document and enforce that `amount`/`currency` are always the account-native ledger values and `original_amount`/`original_currency` are optional source metadata supplied as a pair. Persist the applied rate where conversion occurs and make reports convert the ledger value exactly once.

### 10. BCA import neither identifies own-account transfers nor reconciles running balances

- **Severity:** Medium
- **Location:** `backend/app/parsers/bca_pdf.py::BcaPdfParser._words_to_row`, `_parse_rows`, `_parse_mutasi`; `backend/app/parsers/base_parser.py::BaseParser.save_to_db`
- **Scenario:** The parser extracts a `saldo` column but does not use it to verify the parsed transaction sequence. A debit transfer to the user's Cash account is classified as `EXPENSE`; a matching credit in the other account can be classified as `INCOME`, inflating spending and income analytics. A missing or misread transaction is not caught by a statement-balance reconciliation.
- **Suggested fix (L):** Parse and retain each running balance; reconcile row-by-row against the prior balance and report/block unexplained differences. Add an explicit review/matching stage for likely own-account transfers that creates linked transfer legs, with user confirmation for ambiguous counterparties.

### 11. Two query patterns lack explicit ownership predicates around linked rows

- **Severity:** Low
- **Location:** `backend/app/parsers/base_parser.py::BaseParser.save_to_db` (duplicate lookup); `backend/app/api/routes/transactions.py::delete_transaction` (TransferPair lookups)
- **Scenario:** The import duplicate query searches by `ref_id` without `Transaction.user_id`; current hashes include globally unique account IDs, making an ordinary cross-user collision unlikely. Transfer-pair lookups use globally unique transaction IDs rather than joining both linked transaction rows and checking their owners; malformed/cross-linked pair data could cause the pair link itself to be removed while deleting one user's transaction.
- **Suggested fix (S):** Add `Transaction.user_id == user_id` to import duplicate detection. For pair operations, join through the owned transfer legs, verify both legs (and the fee) belong to the current user, and make the unlink/delete operation atomic. There is no `user_id` column on `TransferPair`, so ownership must be derived and verified through its linked transactions.

### 12. An inactive USD transaction can force an unnecessary net-worth rate lookup

- **Severity:** Low
- **Location:** `backend/app/api/routes/analytics.py::get_net_worth`
- **Scenario:** The net-worth account list correctly excludes inactive accounts, but `has_usd_transaction` searches all user transactions without joining/filtering active accounts. If the only USD transaction belongs to an inactive account and the provider is unavailable, the endpoint can return 503 even though no active USD account needs conversion.
- **Suggested fix (S):** Determine rate necessity from the active accounts included in the net-worth calculation and their scoped transaction currency data, or use account currency if all account transactions are guaranteed to match it. Size S.

## Checks with no current finding

- Net worth filters accounts to `is_active = true`; inactive accounts are not included in its total. Dashboard account cards use the default active-account list.
- Monthly cash flow, category breakdown, and spending-by-account filter by transaction type. Transfer legs are excluded; transfer fee rows are ordinary expenses and are included in these expense views and in account balances.
- Empty category and account-spending responses are empty lists; monthly summaries return zero totals. No division-by-zero case was found in the empty-state paths.
- Transaction, transfer, balance, account, import, and analytics routes reviewed require `CurrentUser` and scope their main financial queries by `user_id`. Nested account-transaction routes verify account ownership and transaction ownership. The query-pattern hardening opportunity for imports/transfer pairs is recorded above.
- Snapshot creation rejects negative amounts. Expense and transfer insufficiency checks now use the same shared balance calculation as display, but amount sign validation and historical-edit adjustment remain open findings above.
- Net-worth and monthly analytics exclude transfer legs from income/expense totals; transfer fees are represented as expenses. Original amount fields do not drive reporting conversions.
- Deleting a parent transfer uses its `TransferPair` to delete both legs and the linked fee; direct fee deletion is rejected. This appears correct in the route implementation. Existing tests cover transfer cascade without a fee and direct fee-deletion rejection, but not deletion of a fee-bearing parent transfer; add that regression test.
- Re-importing the same BCA file is covered and currently skips already-hashed rows. The remaining import finding is that identical legitimate statement rows can collide and the parser does not reconcile the statement's running balance.
- Analytics uses Decimal for money aggregation after rate conversion; a missing required USD rate results in HTTP 503, and the shared frontend currency context exposes stale/unavailable status. Cross-currency transfer entry does not provide equivalent stale-rate transparency and is included in finding 8.

## Ranked proposed change names

1. `validate-money-amounts-and-transfer-rates` — reject invalid amounts and persist/validate cross-currency rate application.
2. `add-opening-balance-adjustments` — introduce an explicit non-income opening-balance and balance-adjustment flow.
3. `reconcile-statement-imports-and-transfers` — reconcile BCA running balances and identify internal transfers.
4. `fix-snapshot-aware-transaction-edits` — make historical edits/deletes and linked-fee edits safe around snapshots.
5. `replace-manual-transaction-hash-deduplication` — distinguish retries from legitimate identical events.
6. `standardize-jakarta-business-time` — align backend/frontend current-month behavior to WIB.
7. `use-decimal-arithmetic-in-frontend` — preserve monetary precision across input, conversion, and display.
8. `harden-transfer-pair-ownership-queries` — enforce linked-row ownership in import and pair operations.
9. `scope-networth-rate-lookup-to-active-accounts` — avoid unnecessary rate dependency for inactive data.
