## Why

The cookie-authenticated API still lacks token revocation checks, write-request Origin validation, login throttling, constant-time admin-key comparison, and production documentation controls. These gaps leave security decisions incomplete before the backend rewrite is ready for deployment.

## What Changes

- Enforce JWT `token_version` against the user's current version and increment it on password change.
- Reject write requests with missing or unlisted Origin values using the configured allowed-origin list.
- Rate limit login attempts by the real client IP and normalized username.
- Compare admin keys with `hmac.compare_digest`.
- Disable Swagger, ReDoc, and OpenAPI routes in production.
- Remove the `auth_utils.py` compatibility facade and import security/password helpers from their owning modules.

## Capabilities

### New Capabilities

- `backend-security-controls`: Origin validation, token revocation, login throttling, and production API documentation policy.

### Modified Capabilities

- `local-admin-auth`: Preserve admin-only registration while requiring constant-time admin-key validation.

## Impact

Backend authentication dependencies and routes, middleware, configuration, OpenAPI startup settings, security utilities, environment templates, and tests. No frontend source, database schema, migration, or real database is changed.
