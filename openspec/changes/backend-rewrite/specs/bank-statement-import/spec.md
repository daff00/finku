## ADDED Requirements

### Requirement: BCA PDF remains the supported production parser
The system SHALL keep BCA PDF import as the supported production parser and
SHALL remove empty or non-production parser paths.

#### Scenario: BCA import remains available
- **WHEN** a user imports a supported BCA PDF
- **THEN** the existing generic import contract remains available
- **AND** the request is routed to the BCA parser.

### Requirement: Import deduplicates by source row
The system SHALL deduplicate import rows using a stable per-source-row hash
that includes the source file identity and occurrence index.

#### Scenario: Same source row is retried
- **WHEN** the same source row appears in a re-uploaded statement
- **THEN** the system skips the duplicate row
- **AND** reports it as a duplicate.
