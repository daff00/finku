## Why

The latest-balance endpoint calculates transfer effects using transfer-pair links, while transaction validation has a separate calculation and net-worth analytics omits transfer legs. As a result, account cards and net worth can disagree with correct stored transfer rows. The date-only transaction model also makes transaction ordering within a timestamped snapshot's day unknowable.

## What Changes

- Consolidate balance effects into one user-scoped calculation shared by transaction validation, the latest-balance endpoint, net worth, and imported-balance snapshots.
- Apply incoming and outgoing transfer directions consistently.
- Define the snapshot boundary as transactions dated strictly after the latest snapshot's calendar day.
- Warn without blocking when a transaction or transfer date is on or before an involved account's latest snapshot date.

## Capabilities

### Modified Capabilities

- `balance-snapshots`: Specify one shared balance calculation and the strict date-only snapshot boundary.

## Impact

- Backend: balance service, transaction/balance/analytics routes, import snapshot calculation, and regression tests.
- Frontend: transaction and transfer forms display snapshot-boundary warnings.
- Documentation: architecture decision and business-logic audit report.
- No schema migration or data mutation is required.
