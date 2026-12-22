## MODIFIED Requirements

### Requirement: Manual transaction deduplication
The system SHALL distinguish an idempotency retry from a legitimate duplicate
business event. Manual entry SHALL NOT be blocked merely because two entries
have the same date, amount, and note.

#### Scenario: Identical manual entries are allowed
- **WHEN** a client submits two manual transactions with identical business
  fields and no idempotency key
- **THEN** the system creates both transactions.

#### Scenario: Duplicate manual transaction is rejected
- **WHEN** a client retries a manual transaction with the same
  `Idempotency-Key`
- **THEN** the system returns the original result without creating another
  transaction.

#### Scenario: Idempotency retry is recognized
- **WHEN** a client retries a manual transaction with the same idempotency key
- **THEN** the system returns the original result without creating another row.

#### Scenario: Similar but different transactions are allowed
- **WHEN** two manual transactions differ in business fields and do not reuse
  an idempotency key
- **THEN** the system creates both transactions.

### Requirement: Import deduplication with silent success
The system SHALL deduplicate import rows by a stable per-source-row hash that
includes source identity, transaction direction, and occurrence index.

#### Scenario: Re-import same statement file
- **WHEN** a client uploads the same statement again
- **THEN** the system skips rows already represented by the source-row hash
- **AND** returns the normalized import result.

#### Scenario: Identical rows in one statement remain distinct
- **WHEN** a statement contains two identical debit rows
- **THEN** the system assigns distinct source-row hashes by occurrence index
- **AND** imports both rows.

#### Scenario: Import result includes error details
- **WHEN** import processing encounters an error
- **THEN** the system returns the normalized import result with
  `error_details` for the failed row.
