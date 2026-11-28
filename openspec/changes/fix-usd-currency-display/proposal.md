## Why

USD account balances are converted to IDR by net-worth analytics but are returned without identifying that currency, so the Dashboard formats an IDR value as USD and can convert it again when the display currency changes. The response and display contract must distinguish native account amounts from their IDR reporting equivalents so account balances and net worth use the active display currency consistently.

## What Changes

- Return each net-worth account's native balance and currency separately from its IDR-converted balance.
- Keep the net-worth total in IDR and make the Dashboard convert that total at most once for USD display.
- Select the correct source amount for account cards based on the active display currency.
- Preserve existing stale/unavailable exchange-rate indicators and avoid rendering fabricated converted amounts.
- Add backend coverage for USD native/IDR balances and total, plus frontend coverage for both display-currency states.

## Capabilities

### New Capabilities

### Modified Capabilities
- `multi-currency-transactions`: Specify the native and IDR account-balance contract and consistent, single-conversion rendering of Dashboard account balances and net worth.

## Impact

- Backend: `AccountBalanceOut`, `/analytics/networth`, and associated analytics tests.
- Frontend: analytics response types, Dashboard account balance selection, account cards, and net-worth formatting.
- No dependencies or database migrations are expected.
