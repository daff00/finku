## ADDED Requirements

### Requirement: Current account balances use one shared calculation
The system SHALL calculate an account's current balance from its latest snapshot and user-scoped transactions using the same balance function for transaction validation, latest-balance responses, net-worth analytics, and import-created snapshots.

#### Scenario: Transfer legs change both account balances
- **WHEN** a transfer after the latest snapshot has an outgoing leg and an incoming leg
- **THEN** the source account balance decreases by its outgoing amount
- **AND** the destination account balance increases by its incoming amount
- **AND** the latest-balance response and net-worth response agree

#### Scenario: Transaction effects are signed by type and direction
- **WHEN** an eligible transaction is included in a current balance
- **THEN** income and incoming transfers add to the balance
- **AND** expenses and outgoing transfers subtract from the balance

#### Scenario: Legacy transfer direction is absent
- **WHEN** an eligible transfer has no direction but belongs to a `TransferPair`
- **THEN** the calculation infers its incoming or outgoing effect from the linked pair

### Requirement: Snapshot cutoff uses calendar-day ordering
The system SHALL include only transactions whose date is strictly later than the latest snapshot's calendar date in WIB (UTC+7), interpreting naive stored timestamps as UTC.

#### Scenario: Transaction before snapshot day
- **WHEN** a transaction date is before the latest snapshot date
- **THEN** the transaction does not affect the current balance

#### Scenario: Transaction on snapshot day
- **WHEN** a transaction date equals the latest snapshot date
- **THEN** the transaction does not affect the current balance

#### Scenario: Transaction after snapshot day
- **WHEN** a transaction date is after the latest snapshot date
- **THEN** the transaction affects the current balance according to its type and transfer direction

### Requirement: Warn when an entry is at or before the snapshot cutoff
The frontend SHALL show a non-blocking warning when a transaction or transfer date is on or before the latest snapshot date for an involved account.

#### Scenario: Manual transaction is on or before its account snapshot
- **WHEN** a user enters or edits a transaction with a date on or before that account's latest snapshot date
- **THEN** the form warns that the entry will not change the displayed balance
- **AND** the user can still save the transaction

#### Scenario: Transfer is on or before either involved snapshot
- **WHEN** a user enters a transfer dated on or before the latest snapshot date of either involved account
- **THEN** the form identifies the affected account or accounts and warns that their displayed balances will not change
- **AND** the user can still save the transfer
