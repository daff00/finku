## ADDED Requirements

### Requirement: Cookie authentication uses a versioned JWT
The system SHALL authenticate users with one HttpOnly cookie containing a
PyJWT JWT that includes `token_version`.

#### Scenario: Valid cookie is accepted
- **WHEN** a request presents a valid cookie whose `token_version` matches the
  user record
- **THEN** the system authenticates the user.

#### Scenario: Stale cookie is rejected
- **WHEN** a request presents a cookie whose `token_version` differs from the
  user record
- **THEN** the system rejects the request as unauthenticated.

### Requirement: Password change invalidates existing cookies
The system SHALL increment `users.token_version` when a password changes.

#### Scenario: Existing cookie is invalidated
- **WHEN** a user changes their password
- **THEN** the user's `token_version` increases
- **AND** cookies issued before the change no longer authenticate.

### Requirement: Cookie lifetime and secure mode are configurable
The system SHALL configure the auth cookie lifetime and Secure flag.

#### Scenario: Default local cookie
- **WHEN** the application runs with default configuration
- **THEN** the cookie lifetime is 7 days and `COOKIE_SECURE` is false.

#### Scenario: HTTPS deployment
- **WHEN** the application is deployed behind HTTPS
- **THEN** `COOKIE_SECURE` is true.
