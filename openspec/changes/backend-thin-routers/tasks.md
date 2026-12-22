## 1. Router foundation and authentication

- [x] 1.1 Replace bearer-only dependency behavior with configured-cookie authentication and update the test client fixture.
- [x] 1.2 Define request/response schemas for the approved ledger API, including signed Decimal-string responses.
- [x] 1.3 Update login/logout to set and clear the auth cookie, and remove the refresh endpoint.

## 2. Service-backed routes

- [x] 2.1 Replace account, transaction, and transfer route logic with service calls and shared pagination.
- [x] 2.2 Add account current-balance and balance-adjustment endpoints; remove balance snapshot routes and registrations.
- [x] 2.3 Replace analytics, exchange-rate, and import routes with service-backed canonical handlers and response models.

## 3. Contract tests and verification

- [x] 3.1 Re-enable or replace skipped route tests for account, transaction, analytics, exchange-rate, import, health, seed, and rate-limit behavior as in scope.
- [x] 3.2 Add tests for cookie login/logout, removed refresh/balance routes, canonical collection paths, adjustments, and transfer idempotency.
- [x] 3.3 Run targeted tests, full backend suite, compile checks, and strict OpenSpec validation; resolve failures.
