## MODIFIED Requirements

### Requirement: Import outcomes are normalized
The system MUST return a consistent import result that reports parsed rows, imported rows, duplicate rows, error count, error details, and warnings regardless of which parser handled the file.

#### Scenario: Unsupported file contents
- **WHEN** a user uploads a statement that the selected parser cannot read
- **THEN** the system returns a safe validation error
- **AND** the response does not expose parser-specific internals.

#### Scenario: Import overlap warning
- **WHEN** existing PDF transactions for the target account overlap the statement period
- **THEN** the result includes a non-blocking warning that duplicates are skipped by source-row identity
- **AND** the import continues.

#### Scenario: Import result includes row errors
- **WHEN** import processing encounters invalid transaction rows
- **THEN** the result includes an error count and safe human-readable error details for those rows.

## ADDED Requirements

### Requirement: Canonical, bounded import request
The import endpoint SHALL be `POST /api/v1/import`, accept the generic account, bank, and file multipart fields, enforce the PDF type and configured size limit, and SHALL NOT register a trailing-slash alias.

#### Scenario: Canonical import path
- **WHEN** a client posts a valid multipart request to `/api/v1/import`
- **THEN** the API handles the request without redirecting.

#### Scenario: Invalid or oversized upload
- **WHEN** the uploaded file has an invalid content type or exceeds 10 MiB
- **THEN** the API rejects it before parsing and creates no transactions.
