## Context

The router rewrite now uses a configured HttpOnly cookie and has removed the
refresh route, but `get_current_user` does not yet compare the JWT version with
the user record. Write requests do not validate Origin, login has no dedicated
identity-based limit, admin-key comparison is ordinary string equality, and
documentation routes are always registered. `auth_utils.py` is a compatibility
facade over the newer security module and still has internal callers.

The target API is same-origin in the home-server deployment, with `ALLOWED_ORIGINS`
already configured for CORS. No schema change or frontend source change is
needed.

## Goals / Non-Goals

**Goals:**

- Enforce immediate cookie revocation after password changes through
  `token_version`.
- Reject missing or unlisted Origin values on write requests while allowing
  safe methods and configured origins.
- Throttle login requests by client IP plus normalized username.
- Use constant-time admin-key comparison and remove the compatibility facade.
- Disable interactive and schema documentation routes in production.

**Non-Goals:**

- Add a token denylist, refresh tokens, CAPTCHA, or a new rate-limit backend.
- Change financial services, API payloads, database schema, or migration
  behavior.
- Modify frontend source, nginx security headers, or the deployed proxy
  topology.

## Decisions

1. **Validate Origin in middleware.** Add a small HTTP middleware that skips
   `GET`, `HEAD`, and `OPTIONS`; all other methods require an exact configured
   Origin. Place it inside CORS middleware so denied responses retain CORS
   headers for configured clients. Reject missing and mismatched values with a
   generic 403 response. Per-route checks and Referer fallbacks are rejected
   because they are easy to omit and less deterministic.
2. **Use the existing JWT version helpers.** After looking up the user,
   `get_current_user` validates the decoded version against `users.token_version`.
   A successful password change increments the version before commit. Existing
   cookies are rejected on the next request; no server-side session table is
   introduced.
3. **Use SlowAPI with a login-specific key.** A form dependency records a
   normalized username on `request.state` before the endpoint rate-limit wrapper
   runs. The login key combines that value with SlowAPI's request client
   address, which Uvicorn already resolves from the configured reverse-proxy
   forwarding headers. Add `LOGIN_RATE_LIMIT` with a `10/minute` default.
   Authentication-cookie limits remain independent.
4. **Separate password hashing from token security.** Move bcrypt helpers into
   `core/passwords.py`; JWT and cookie helpers remain in `core/security.py`.
   Update all internal callers and delete `core/auth_utils.py` rather than
   retaining another compatibility layer.
5. **Configure documentation when building the app.** Use a small app factory
   with an environment argument so production route registration can be
   tested without mutating global settings. Production sets docs, ReDoc, and
   OpenAPI URLs to `None`; non-production keeps the existing routes.
6. **Compare the admin key with `hmac.compare_digest`.** The endpoint preserves
   the current 403 response and registration contract; only the comparison
   primitive changes.

## Risks / Trade-offs

- [A deployment has a missing or incorrect allowed-origin entry] → Browser
  write requests are rejected; document that deployed frontend origins must be
  present in `ALLOWED_ORIGINS` and keep local defaults covered by tests.
- [Login limiter sees a proxy address instead of a client address] → Use the
  request client address after Uvicorn's existing proxy-header handling and
  ensure the proxy overwrites, rather than appends untrusted values to,
  `X-Forwarded-For`.
- [Password change invalidates the current cookie too] → Return the existing
  success response and require reauthentication on the next protected request,
  which is the intended immediate-revocation behavior.

## Migration Plan

No database migration is needed. Deploy the application with the new
`LOGIN_RATE_LIMIT` configuration (or use its default), verify `ALLOWED_ORIGINS`,
and restart the backend. Rollback is an application-code rollback; already
issued cookies will be accepted again only if the previous code did not check
`token_version`, so rotate credentials if rollback is required after a
security incident.

## Open Questions

None.
