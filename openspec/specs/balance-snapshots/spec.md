## Purpose

Provides persistent balance snapshot creation and historical retrieval to establish baseline balances for personal net worth calculations.

## Requirements

### Requirement: Record Balance Snapshot
The system SHALL allow authenticated users to record a point-in-time balance snapshot for an account owned by them via `POST /api/v1/balances`.

#### Scenario: Successfully create balance snapshot
- **WHEN** an authenticated user posts a valid payload with `account_id` and non-negative `amount`
- **THEN** the system persists the snapshot and returns HTTP 201 Created with the balance details.

#### Scenario: Reject negative snapshot amount
- **WHEN** an authenticated user attempts to create a balance snapshot with amount less than zero
- **THEN** the system rejects the request with HTTP 400 Bad Request.

#### Scenario: Reject snapshot for non-existent or foreign account
- **WHEN** a user posts a balance snapshot for an account ID that does not exist or belongs to another user
- **THEN** the system responds with HTTP 404 Not Found.

### Requirement: List Balance Snapshots
The system SHALL allow authenticated users to list their recorded balance snapshots via `GET /api/v1/balances` with optional filtering by `account_id` and pagination.

#### Scenario: List snapshots with account filter
- **WHEN** an authenticated user queries `GET /api/v1/balances?account_id={id}`
- **THEN** the system returns only snapshots belonging to the specified account and owned by the authenticated user with HTTP 200 OK.

### Requirement: Atomically create account baseline
The system SHALL create a zero-valued balance snapshot at the Unix epoch in the same database transaction as a new account.

#### Scenario: Account and baseline are committed together
- **WHEN** an authenticated user successfully creates an account
- **THEN** the account and its zero baseline snapshot, scoped to that user, are both persisted
- **AND** the baseline's `recorded_at` is `1970-01-01T00:00:00+00:00`.

#### Scenario: Baseline creation fails
- **WHEN** creation of the account's baseline snapshot fails
- **THEN** the account and baseline are both rolled back.

### Requirement: Calculate current balances consistently
The system SHALL calculate an account's current balance from its latest snapshot and user-scoped transactions using one consistent balance calculation for transaction validation, latest-balance responses, net-worth analytics, and import-created snapshots.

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
- **WHEN** an eligible transfer has no direction but belongs to a transfer pair
- **THEN** the calculation infers its incoming or outgoing effect from the linked pair

### Requirement: Apply a calendar-day snapshot cutoff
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
