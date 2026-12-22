## 1. Ledger and account services

- [x] 1.1 Replace snapshot balance logic with the single scoped signed-ledger `account_balance` function.
- [x] 1.2 Add user-scoped account operations and balance-adjustment service behavior.

## 2. Transactions and transfers

- [x] 2.1 Add ordinary transaction create, update, delete, and idempotent replay behavior over signed rows.
- [x] 2.2 Add same- and cross-currency transfer groups, source-only idempotency keys, fee rows, and rollback-safe current-funds checks.

## 3. Analytics and exchange rates

- [x] 3.1 Add net-worth and account analytics using each account's native ledger balance and one IDR conversion per non-IDR account.
- [x] 3.2 Add Decimal exchange-rate pair caching, stale-cache behavior, and explicit unavailable-rate errors.

## 4. Statement import and verification

- [x] 4.1 Add BCA PDF import validation, stable row identity, overlap warnings, and duplicate skipping.
- [x] 4.2 Add focused service tests for user isolation, current-funds rollback, transfers, conversion counts, rate failures, and import limits/deduplication.
- [x] 4.3 Run focused service tests and the full backend suite; resolve failures without changing routes or frontend.
