## Context

See `proposal.md` for the motivation and `specs/multi-currency-transactions/spec.md` for the behavior contract. The `/analytics/networth` loop currently converts every account's `current` balance to IDR, adds that value to the IDR `total`, then returns the converted value as the only `balance` field. The Dashboard copies that field into `balanceMap`; `AccountGrid` then calls `formatAmount(balance, account.currency)`. For USD accounts this treats the already-IDR amount as USD, producing the wrong symbol and a second conversion when IDR is selected. `NetWorthCard` passes the IDR total to `formatAmount` with its IDR default source, which is the correct source contract, but needs explicit coverage for currency-toggle behavior.

`AccountBalanceOut` is also used by `/analytics/accounts`, where `balance` means monthly IDR spending rather than an account balance. The app shell already exposes stale/unavailable rate indicators, and `CurrencyContext.formatAmount` avoids a converted numeric amount when its rate is unavailable.

When `/analytics/networth` returns 503, its query has no balance data; the Dashboard must not interpret missing data as a genuine zero balance.

## Goals / Non-Goals

**Goals:**
- Keep backend calculations in `Decimal` and expose a native account balance/currency alongside its IDR equivalent; keep the aggregate total in IDR.
- Ensure Dashboard cards select one source amount for the active display currency and format it through the shared currency context.
- Preserve the monthly spending endpoint's existing response semantics and the app shell's rate-status indicators.
- Verify USD and IDR display states and exchange-rate failure behavior.

**Non-Goals:**
- Change transaction storage, exchange-rate acquisition/caching, or other analytics calculations.
- Add migrations or alter stored balances.

## Decisions

- **Calculate and return two explicit per-account values.** Keep the existing IDR calculation as the source for `idr_balance` and the IDR total. Calculate the native amount in the account's currency using the existing snapshot-plus-subsequent-transactions rules; transaction creation already enforces that transaction currency matches its account. Return that native amount as `balance` with `currency`. Use `Decimal` throughout. This is preferred to converting in the browser from the existing IDR-only value, which loses the native amount and caused the USD label bug.
- **Keep the monthly-spending response independent.** Since `/analytics/accounts` also uses `AccountBalanceOut` but its `balance` is monthly spending, give that endpoint a response schema matching its current fields rather than imposing the net-worth native/IDR contract on spending data. This avoids an unrelated API behavior change.
- **Choose the account-card source once.** In IDR mode, format `idr_balance` as IDR. In USD mode, use native `balance` for USD accounts; use `idr_balance` as the source for IDR accounts. Pass that source currency to `CurrencyContext.formatAmount`, so each card converts at most once.
- **Keep the net-worth total's source explicitly IDR.** Pass the backend total to the shared formatter as IDR; render it directly in IDR mode or divide it once for USD mode. Reuse its loading/unavailable placeholders and the existing app-shell stale/unavailable indicator rather than adding fallback rates or amounts.
- **Preserve unavailable analytics state.** If the net-worth query has no response, render an unavailable placeholder for the total and account balances rather than manufacturing zeros. A real zero returned by the API remains a real zero.
- **Test the behavior at both boundaries.** Extend the backend mixed-currency net-worth test to assert the USD native amount, currency, IDR equivalent, and total. Add a focused frontend test for both account display-currency states if the existing test setup permits; otherwise document and perform a manual toggle check for a USD account and net-worth total.

## Risks / Trade-offs

- **[Changing the meaning of `balance` for `/analytics/networth` can affect existing clients]** → Include `currency` and `idr_balance` in the same response and update the TypeScript contract and Dashboard together; keep `/analytics/accounts` stable with a distinct schema.
- **[Native and converted values could drift if calculated from different transaction sets]** → Derive both from the same account, snapshot boundary, and transaction rows, and assert their relationship in backend tests.
- **[A missing exchange rate can make IDR totals unavailable in USD display]** → Preserve the existing status indicator and non-numeric formatter output; never substitute a guessed rate.

## Migration Plan

No database migration is required. Deploy backend and frontend changes together because the net-worth response fields and meaning of `balance` change. Rollback by reverting both application changes; persisted financial data is unaffected.
