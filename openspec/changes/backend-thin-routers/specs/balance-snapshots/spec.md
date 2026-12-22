## REMOVED Requirements

### Requirement: Record Balance Snapshot
**Reason**: The ledger model removes the balance snapshot table and snapshot API.
**Migration**: Read the current balance from `/api/v1/accounts/{id}/balance`; reconcile reported balances through `/api/v1/accounts/{id}/balance-adjustments`.

### Requirement: List Balance Snapshots
**Reason**: Historical balance snapshots are not part of the target ledger contract.
**Migration**: Use transaction history for the audit trail and the account balance endpoint for current balance.

### Requirement: Atomically create account baseline
**Reason**: Account creation no longer creates a synthetic epoch balance row.
**Migration**: New accounts begin with a zero balance derived from the absence of ledger entries.

### Requirement: Apply a calendar-day snapshot cutoff
**Reason**: There is no snapshot cutoff in the signed-ledger model; current balance uses transaction dates through the current Jakarta day.
**Migration**: Future-dated transactions remain visible but are excluded from the current balance.

### Requirement: Warn when an entry is at or before the snapshot cutoff
**Reason**: The snapshot cutoff no longer exists in the target model.
**Migration**: No snapshot-date warning is needed for ledger mutations.

## MODIFIED Requirements

### Requirement: Calculate current balances consistently
The system SHALL calculate an account's current balance by summing signed ledger entries for that account and authenticated user, through the current date in Asia/Jakarta. One `account_balance` function SHALL be used for transaction and transfer validation, net-worth analytics, balance adjustment, and current-balance responses. Mutations SHALL flush before recomputing the current balance and SHALL roll back if a business rule fails.

#### Scenario: Transfer legs change both account balances
- **WHEN** a transfer after account creation has an outgoing leg and an incoming leg
- **THEN** the source account balance decreases by its signed outgoing amount
- **AND** the destination account balance increases by its signed incoming amount
- **AND** the current-balance response and net-worth response agree.

#### Scenario: Signed transaction effects
- **WHEN** a ledger transaction is included in a current balance
- **THEN** income and incoming transfer entries add their signed amount
- **AND** expenses and outgoing transfer entries subtract their signed amount.

#### Scenario: Future-dated transaction
- **WHEN** a transaction date is later than the current Jakarta date
- **THEN** the transaction remains in transaction history
- **AND** it does not affect the current-balance response.

#### Scenario: Reconcile a reported balance
- **WHEN** an authenticated user submits a reported balance for an owned account
- **THEN** the service computes the difference from the current ledger balance and creates one signed ADJUSTMENT if the difference is non-zero
- **AND** the resulting balance equals the reported amount.
