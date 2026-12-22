## Purpose

Defines the transaction-ledger contract for account balances, explicit
adjustments, and transfer groups in the rewritten backend.

## ADDED Requirements

### Requirement: Account balance is derived from ledger rows
The system SHALL derive an account balance by summing its transaction ledger
rows in account-native currency.

#### Scenario: Balance reflects all ledger rows
- **WHEN** a user asks for an account balance
- **THEN** the system returns the sum of the account's ledger rows
- **AND** deleted rows are excluded.

### Requirement: Adjustment rows set or correct account balances
The system SHALL support an ADJUSTMENT transaction type that sets an opening
balance or corrects the account to a bank-reported balance.

#### Scenario: Opening adjustment
- **WHEN** a user creates an opening ADJUSTMENT
- **THEN** the ledger balance changes by the adjustment amount
- **AND** the adjustment is excluded from income and expense analytics.

#### Scenario: Record bank balance
- **WHEN** a user records a bank balance that differs from the current ledger
- **THEN** the system creates an ADJUSTMENT equal to the difference
- **AND** the account balance becomes the bank-reported balance.

### Requirement: Transfer rows share a transfer group
The system SHALL represent a transfer as two ledger rows with the same
transfer_group_id and SHALL represent a transfer fee as a third row in that
same group.

#### Scenario: Transfer has two rows
- **WHEN** a user creates a transfer
- **THEN** the source and destination rows share one transfer_group_id
- **AND** the source row decreases its account and the destination row increases
  its account.

#### Scenario: Transfer fee belongs to the same group
- **WHEN** a transfer includes a fee
- **THEN** the fee is a ledger row in the transfer's transfer_group_id
- **AND** deleting the transfer removes all rows in that group.
