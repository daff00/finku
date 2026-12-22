## Purpose

Provides shared core primitives for configuration, database sessions,
security, errors, money, user scoping, and Jakarta/UTC time.

## ADDED Requirements

### Requirement: One scoped-query helper
The backend SHALL provide one helper that adds the authenticated user's
ownership predicate to every user-scoped query.

#### Scenario: Financial query is scoped
- **WHEN** a service asks for a user-scoped query
- **THEN** the helper applies the authenticated `user_id` predicate
- **AND** the service does not repeat ownership filters.

### Requirement: One money type
The backend SHALL use one Decimal money type for Python models and schemas.

#### Scenario: Money remains Decimal
- **WHEN** a core money value is created or validated
- **THEN** the value is a Decimal with cent precision
- **AND** no float arithmetic is used.

### Requirement: One domain-error handler
The backend SHALL convert domain exceptions to one safe API error shape.

#### Scenario: Domain error is returned
- **WHEN** a service raises a domain exception
- **THEN** the handler returns the configured status, safe message, code, and
  details
- **AND** internal exception details are not exposed.

### Requirement: One Jakarta/UTC time module
The backend SHALL use one module for UTC technical timestamps and
Asia/Jakarta calendar dates.

#### Scenario: Current Jakarta date is computed
- **WHEN** a caller asks for the current business date
- **THEN** the module returns the Asia/Jakarta calendar date
- **AND** technical timestamps remain timezone-aware UTC values.
