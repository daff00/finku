## ADDED Requirements

### Requirement: Versioned authentication tokens
The API SHALL accept an authentication cookie only when its JWT `token_version` is an integer equal to the authenticated user's current `token_version`. A successful password change SHALL increment the user's version so all previously issued cookies are invalidated.

#### Scenario: Reject a stale token
- **WHEN** a validly signed cookie contains a token version that differs from the user's current version
- **THEN** protected endpoints return HTTP 401 without returning user data.

#### Scenario: Password change invalidates existing cookies
- **WHEN** a user successfully changes their password
- **THEN** the user's token version is incremented
- **AND** a previously issued cookie is rejected on the next protected request.

### Requirement: Validate Origin on write requests
The API SHALL skip Origin validation for safe `GET`, `HEAD`, and `OPTIONS` methods. Every other request SHALL include an Origin value exactly matching an entry in the configured `ALLOWED_ORIGINS`; missing or unlisted Origin values SHALL receive HTTP 403 with a safe error response.

#### Scenario: Reject a write request without Origin
- **WHEN** a client sends a write request without an Origin header
- **THEN** the API returns HTTP 403 before performing the operation.

#### Scenario: Reject an unlisted Origin
- **WHEN** a client sends a write request with an Origin not present in `ALLOWED_ORIGINS`
- **THEN** the API returns HTTP 403 without disclosing which Origin check failed.

#### Scenario: Permit configured Origin and safe requests
- **WHEN** a write request has an Origin listed in `ALLOWED_ORIGINS`, or a safe request omits Origin
- **THEN** the request proceeds to normal routing and authentication.

### Requirement: Rate limit login attempts by client and username
The API SHALL apply the configured login rate limit to attempts keyed by the real client IP address and a normalized username, independently of authentication-cookie rate-limit keys.

#### Scenario: Login limit is reached
- **WHEN** the same client IP and normalized username exceed the configured login limit
- **THEN** further login attempts for that key receive HTTP 429.

#### Scenario: Login identities have separate limits
- **WHEN** the username or client IP differs
- **THEN** the request uses the corresponding distinct login rate-limit key.

### Requirement: Disable API documentation in production
The application SHALL disable `/docs`, `/redoc`, and `/openapi.json` when `ENVIRONMENT` is production, while retaining them in non-production environments.

#### Scenario: Production documentation routes are unavailable
- **WHEN** the application starts with production environment configuration
- **THEN** requests to `/docs`, `/redoc`, and `/openapi.json` return HTTP 404.

#### Scenario: Development documentation remains available
- **WHEN** the application starts outside production
- **THEN** the configured API documentation routes remain available.
