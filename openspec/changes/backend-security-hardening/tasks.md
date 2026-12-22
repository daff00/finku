## 1. Authentication revocation and utilities

- [x] 1.1 Enforce `token_version` in `get_current_user` and increment it on successful password change.
- [x] 1.2 Move password hashing helpers to `core/passwords.py`, update internal imports, and remove `core/auth_utils.py`.

## 2. Request and login protections

- [x] 2.1 Add Origin validation middleware for write requests using configured allowed origins; preserve safe-method and CORS behavior.
- [x] 2.2 Add configurable login throttling keyed by real client IP and normalized username.
- [x] 2.3 Use `hmac.compare_digest` for admin-key validation.

## 3. Production configuration and verification

- [x] 3.1 Disable docs, ReDoc, and OpenAPI routes in production while preserving non-production docs.
- [x] 3.2 Update environment/deployment documentation for the login rate limit and Origin requirements.
- [x] 3.3 Add security regression tests and run the complete backend suite, compile checks, and strict OpenSpec validation.
