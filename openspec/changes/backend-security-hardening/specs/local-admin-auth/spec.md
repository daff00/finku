## MODIFIED Requirements

### Requirement: Admin-Only User Registration
The system SHALL restrict user registration via `POST /api/v1/auth/register` exclusively to requests providing a valid administrative key in the `X-Admin-Key` header matching `ADMIN_SECRET_KEY`. The key comparison SHALL use a constant-time comparison function.

#### Scenario: Registration with valid admin key
- **WHEN** a client provides a valid `X-Admin-Key` header matching `ADMIN_SECRET_KEY` with unique user credentials
- **THEN** the system creates the user and returns HTTP 201 Created with the user record.

#### Scenario: Registration with missing or invalid admin key
- **WHEN** a client submits a registration request without `X-Admin-Key` or with an invalid key
- **THEN** the system rejects the request with HTTP 403 Forbidden.

#### Scenario: Admin key comparison is constant-time
- **WHEN** the registration endpoint compares a supplied key with `ADMIN_SECRET_KEY`
- **THEN** it uses `hmac.compare_digest` rather than ordinary string equality.
