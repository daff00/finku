## 1. Regression coverage

- [x] 1.1 Add an API regression using the reported BCA snapshot, Cash baseline/income, and 400,000 transfer, asserting both latest balances and net worth.
- [x] 1.2 Add before/same-day/after snapshot boundary coverage and update same-day net-worth expectations.

## 2. Shared balance implementation

- [x] 2.1 Implement the user-scoped shared balance function with signed income, expense, and transfer effects.
- [x] 2.2 Route transaction validation, latest-balance responses, net-worth analytics, and import snapshots through the shared function.
- [x] 2.3 Document the strict snapshot-day boundary and preserve Decimal/native currency behavior.

## 3. User warning and validation

- [x] 3.1 Add a non-blocking snapshot warning to manual transaction and transfer creation.
- [x] 3.2 Add the same warning to transaction editing and use Tailwind theme tokens.
- [x] 3.3 Run backend tests and the frontend production build.
