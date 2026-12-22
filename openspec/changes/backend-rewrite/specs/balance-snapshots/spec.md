## MODIFIED Requirements

### Requirement: Calculate current balances consistently
The system SHALL calculate an account's current balance from its transaction
ledger using one consistent balance calculation for display, validation,
net-worth analytics, and import.

#### Scenario: Transfer legs change both account balances
- **WHEN** a transfer has an outgoing ledger row and an incoming ledger row
- **THEN** the source account balance decreases by its outgoing amount
- **AND** the destination account balance increases by its incoming amount
- **AND** display, validation, and net-worth use the same result.

#### Scenario: Adjustment rows change the balance
- **WHEN** an ADJUSTMENT row is created
- **THEN** the account balance changes by that row's amount
- **AND** the adjustment is excluded from income and expense analytics.

#### Scenario: Transaction effects are signed by type and direction
- **WHEN** an existing transaction is migrated
- **THEN** its type and legacy direction are converted to a signed ledger
  amount
- **AND** income and destination transfers are positive, while expenses,
  source transfers, and fees are negative.

#### Scenario: Legacy transfer direction is absent
- **WHEN** a legacy transfer row has no direction
- **THEN** migration infers its source or destination role from its
  `TransferPair`
- **AND** assigns the signed amount and `transfer_group_id`.

## REMOVED Requirements

### Requirement: Record Balance Snapshot
**Reason**: Balance snapshots are not a calculation source in the target ledger
model.
**Migration**: Convert existing snapshots to adjustment rows or preserve them
as audit-only historical records according to the approved migration plan.

### Requirement: Atomically create account baseline
**Reason**: The Unix-epoch baseline snapshot is replaced by a transaction
ledger with explicit opening adjustments.
**Migration**: Create an opening ADJUSTMENT only when an account has an
non-zero starting balance.
