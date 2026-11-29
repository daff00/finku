## Context

`transactions.compute_current_balance` and `balances.compute_current_balance` implement separate balance formulas. Net-worth analytics has another path that sums income and expenses only, so transfer legs never change its account balances. The dashboard renders the net-worth API response, while its account cards select the native or IDR value from that response; neither frontend component independently computes an account balance. The import parser also calculated an updated snapshot separately.

Snapshots record a timestamp, but transaction dates are calendar dates with no time or timezone. Comparing a transaction's `created_at` to `recorded_at` therefore uses entry time rather than transaction time and cannot consistently resolve same-day ordering.

## Decisions

- Put the shared calculation in `app.services.balances.compute_current_balance`. It selects the latest user/account snapshot ordered by `recorded_at DESC, id DESC`, then aggregates only rows for that user and account.
- Apply `INCOME` as positive, `EXPENSE` as negative, and `TRANSFER` according to its `direction`. For older transfer rows without direction, infer the leg from the linked `TransferPair`; leave unlinked rows neutral rather than inventing a direction.
- Convert the snapshot timestamp to its WIB (UTC+7) calendar date, interpreting naive stored timestamps as UTC, and include only transactions with `Transaction.date > snapshot_date`. A same-day transaction is excluded because ordering cannot be established.
- Use the native account balance as the net-worth input and convert it once using the account's currency. Keep current active-account selection and the existing exchange-rate failure behavior.
- Keep balance snapshots as explicit stored checkpoints. After import, compute the checkpoint amount with the same shared function rather than using a separate transaction sum.
- Use the existing latest-balance endpoint's `recorded_at` in forms to display a non-blocking warning. Do not prevent saving historical transactions.

## Risks / Trade-offs

- Same-day transactions are deliberately excluded even if entered after the snapshot timestamp; users receive a warning and can record a new snapshot when appropriate.
- The legacy `TransferPair` fallback keeps older null-direction rows calculable, but null direction values remain data quality issues to report and reconcile separately.
- Net-worth totals convert each native account balance once. Monthly cash-flow summaries continue converting transaction amounts individually because they report period flows rather than account state.

## Migration Plan

No database migration or data rewrite is required. Deploy backend and frontend changes together. The live database check found no transfer rows with a null direction.
