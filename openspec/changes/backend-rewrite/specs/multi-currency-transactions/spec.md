## ADDED Requirements

### Requirement: Ledger amounts remain account-native
The system SHALL store every transaction amount in the account's currency and
SHALL use the original amount fields only as source metadata.

#### Scenario: Account-native transaction is stored
- **WHEN** a user creates a transaction for a USD account
- **THEN** the ledger amount and currency are USD
- **AND** source metadata is optional and cannot change the ledger value.

### Requirement: Net-worth conversion happens exactly once per account
The system SHALL convert each account's native balance to IDR exactly once
before aggregating net worth.

#### Scenario: USD account conversion succeeds
- **WHEN** a usable USD-to-IDR rate is available
- **THEN** the account's native USD balance is converted once
- **AND** the result is added to the IDR net-worth total.

#### Scenario: USD account conversion fails
- **WHEN** no usable USD-to-IDR rate is available
- **THEN** the API returns HTTP 503
- **AND** no invented or hardcoded rate is used.
