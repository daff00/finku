## 1. Backend balance contract

- [x] 1.1 Update the net-worth account response to expose native `balance`, its `currency`, and separate `idr_balance`; keep all amounts as `Decimal` and keep `total` in IDR.
- [x] 1.2 Calculate native and IDR per-account balances from the same snapshot and transaction rows; preserve the 503 behavior when USD-to-IDR conversion is unavailable.
- [x] 1.3 Keep `/analytics/accounts` monthly-spending response semantics unchanged by separating its response schema from the net-worth account-balance schema.
- [x] 1.4 Extend the USD net-worth backend test to assert the USD native amount, currency, IDR amount, and IDR total; retain coverage for missing exchange rates.

## 2. Dashboard currency display

- [x] 2.1 Update TypeScript analytics types for native balance, account currency, and IDR balance, keeping money fields as strings.
- [x] 2.2 Update Dashboard account-balance selection to format each account from the correct source field once, and format the IDR net-worth total directly as IDR or convert it once for USD.
- [x] 2.3 Verify stale rates still show the existing indicator; missing rate conversions and a 503 with no balance data never show fabricated numeric amounts.
- [x] 2.4 Add focused frontend tests for IDR and USD display states on a USD account and missing rate/data states.

## 3. Validation

- [x] 3.1 Run the backend test suite with `uv run pytest tests/ -v`.
- [x] 3.2 Run the frontend build and the focused frontend test or documented manual check.
