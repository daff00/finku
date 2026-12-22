## ADDED Requirements

### Requirement: Admin key comparison is constant time
The system SHALL compare the supplied administrative key with
ADMIN_SECRET_KEY using a constant-time comparison.

#### Scenario: Invalid admin key is rejected
- **WHEN** a registration request supplies an invalid administrative key
- **THEN** the system rejects the request
- **AND** comparison does not expose timing differences.

### Requirement: Login failures are rate limited
The system SHALL apply a login-specific failure limit to reduce brute-force
attempts.

#### Scenario: Login failures exceed the limit
- **WHEN** repeated login failures exceed the configured limit
- **THEN** the system returns a throttled response
- **AND** successful authentication remains available after the configured
  reset window.
