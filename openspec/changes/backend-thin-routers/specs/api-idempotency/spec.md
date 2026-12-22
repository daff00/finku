## REMOVED Requirements

### Requirement: Manual transaction deduplication
**Reason**: Identical legitimate manual events must not be conflated by a deterministic business-event hash.
**Migration**: Clients send an `Idempotency-Key` for retry safety; distinct requests without a key remain distinct.

### Requirement: Transfer deduplication with atomic safety
**Reason**: The old duplicate-conflict contract is replaced by source-row idempotency keys and signed transfer groups.
**Migration**: Send an `Idempotency-Key`; matching retries return the original group and mismatched payloads return 422.

### Requirement: Balance snapshots allow duplicate timestamps
**Reason**: Balance snapshots are removed from the target schema and API.
**Migration**: Use ledger entries and account balance-adjustment endpoints.

### Requirement: No explicit idempotency-key header required
**Reason**: Retry identity is now supplied by the client and stored independently from imported source-row identity.
**Migration**: Send the same `Idempotency-Key` for retries of one user action.

### Requirement: Preserve transfer fee links during deletion
**Reason**: TransferPair links are removed; transfer and fee rows share a transfer group.
**Migration**: Delete either transfer leg to remove the group, including its fee row.

## ADDED Requirements

### Requirement: Idempotency-key replay semantics
The system SHALL scope an idempotency key to the authenticated user and store a transfer key only on the source row. A matching normalized payload SHALL replay the original result; a different payload using the same key SHALL return HTTP 422.

#### Scenario: Matching transaction replay
- **WHEN** a user repeats a transaction request with the same key and normalized payload
- **THEN** the API returns the original transaction without creating another row.

#### Scenario: Mismatched transfer replay
- **WHEN** a user reuses a transfer key with different accounts, date, amounts, fee, or note
- **THEN** the API returns HTTP 422 and does not create another group.

#### Scenario: Transfer key storage
- **WHEN** a transfer with an idempotency key is created
- **THEN** the key is stored on the source row only.

### Requirement: Idempotent deletion of ledger data
The system SHALL return HTTP 204 for deletion of a missing account or transaction. Deleting a transfer leg SHALL delete the entire group, and deleting an associated fee row independently SHALL be rejected.

#### Scenario: Delete a transfer group
- **WHEN** a user deletes either leg of an owned transfer group
- **THEN** all rows in that group are deleted atomically and the API returns HTTP 204.

#### Scenario: Delete a missing transaction
- **WHEN** a user deletes a transaction that does not exist or is not owned by them
- **THEN** the API returns HTTP 204 without disclosing another user's data.

#### Scenario: Delete fee row directly
- **WHEN** a user attempts to delete a fee row that belongs to a transfer group
- **THEN** the API rejects the operation and leaves the group unchanged.
