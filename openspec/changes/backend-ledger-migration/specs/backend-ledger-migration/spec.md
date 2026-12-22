## Purpose

Defines the target signed-ledger schema and the verified SQLite migration
needed before services and routes are rewritten.

## ADDED Requirements

### Requirement: Signed ledger transaction schema
The backend SHALL represent ledger amounts as signed Numeric(18,2) values and
SHALL enforce type-specific sign constraints.

#### Scenario: Valid signed transaction is stored
- **WHEN** an INCOME row has a positive amount or an EXPENSE row has a negative
  amount
- **THEN** the database accepts it.

#### Scenario: Invalid sign is rejected
- **WHEN** an INCOME row has a non-positive amount or an EXPENSE row has a
  non-negative amount
- **THEN** the database rejects it.

### Requirement: Transfer group invariants
The backend SHALL represent transfer legs by `transfer_group_id` and SHALL
enforce the target transfer-group invariants.

#### Scenario: Valid transfer group
- **WHEN** a transfer group has exactly two transfer rows with opposite signs
- **THEN** the migration verifier accepts the group.

#### Scenario: Corrupted transfer group
- **WHEN** a transfer group has a flipped sign or missing leg
- **THEN** the migration verifier fails.

### Requirement: Migration preflight and verification
The migration SHALL report duplicate active account names and original metadata
counts before changing schema, and the verifier SHALL independently check
row counts, totals, transfer groups, and opening adjustments.

#### Scenario: Fixture migration succeeds
- **WHEN** the old-schema fixture is upgraded in a temporary database
- **THEN** the migration creates the target schema and verifier output passes.

#### Scenario: Deliberately corrupted copy fails
- **WHEN** a copied after-migration database has a flipped transfer sign,
  wrong opening adjustment, or missing account
- **THEN** the verifier exits with status 1.
