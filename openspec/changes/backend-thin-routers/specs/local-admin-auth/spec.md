## ADDED Requirements

### Requirement: Cookie-based authentication
The API SHALL use the configured HttpOnly authentication cookie for authenticated requests. Login SHALL set the cookie without returning a bearer token in the response body, and logout SHALL clear the cookie.

#### Scenario: Successful login
- **WHEN** a client submits valid login credentials
- **THEN** the API sets the configured HttpOnly, SameSite=Strict cookie with the configured Secure policy
- **AND** the response body contains no access token.

#### Scenario: Authenticated request uses cookie
- **WHEN** a client sends a valid auth cookie to a protected endpoint
- **THEN** the API authenticates the user represented by that cookie.

#### Scenario: Logout clears cookie
- **WHEN** an authenticated client logs out
- **THEN** the API clears the configured auth cookie.

### Requirement: Refresh endpoint is absent
The API SHALL NOT expose a refresh-token flow or `POST /api/v1/auth/refresh`.

#### Scenario: Request refresh endpoint
- **WHEN** a client requests `POST /api/v1/auth/refresh`
- **THEN** the API returns not found.
