## 1. Stage 1 Design

- [ ] 1.1 Export the current OpenAPI contract to
  `docs/contract/openapi-before.json`.
- [ ] 1.2 Add characterization tests for auth, accounts, transactions,
  transfers, balances/net worth, analytics, import, and exchange rate.
- [ ] 1.3 Mark known buggy behavior explicitly.
- [ ] 1.4 Write `docs/backend-design.md` with module layout, data model,
  balance function, API decisions, errors, security, DRY map, migration,
  and open questions.
- [ ] 1.5 Add and exercise the migration verification script against
  temporary databases.
- [ ] 1.6 Stop for explicit approval before Stage 2.

## 2. Stage 2 Approval Gate

- [ ] 2.1 Resolve the open questions in `docs/backend-design.md`.
- [ ] 2.2 Create one OpenSpec change for each independently verifiable
  implementation step.
- [ ] 2.3 Confirm the full backend suite and frontend baseline before
  implementation.

## 3. Core Rewrite Change

- [ ] 3.1 Create `backend-core-rewrite` with config, database, security,
  domain errors, money, scoped-query, pagination, and time utilities.
- [ ] 3.2 Run the focused core tests and full backend suite.

## 4. Models and Migration Change

- [ ] 4.1 Create `backend-ledger-migration` with the target SQLAlchemy
  models and Alembic migration.
- [ ] 4.2 Migrate a temporary backup copy and run the per-account verifier.
- [ ] 4.3 Run the focused migration tests and full backend suite.

## 5. Service Rewrite Change

- [ ] 5.1 Create `backend-domain-services` with ledger/balance,
  transactions, transfers, accounts, analytics, exchange rate, and import
  services.
- [ ] 5.2 Run the focused service tests and full backend suite.

## 6. Router Rewrite Change

- [ ] 6.1 Create `backend-thin-routers` with routers that only parse, call
  services, and return responses.
- [ ] 6.2 Run the focused route tests and full backend suite.

## 7. Frontend Contract Change

- [ ] 7.1 Create `frontend-contract-adjustments` for types, services, and
  hooks required by accepted API contract changes only.
- [ ] 7.2 Run frontend tests and the production build.

## 8. Cleanup and Documentation Change

- [ ] 8.1 Create `backend-rewrite-cleanup` to remove old code paths,
  duplicate routes, empty parsers, unused config, and compatibility shims.
- [ ] 8.2 Update `CLAUDE.md`, `architecture.md`, `README.md`, and OpenSpec
  specs.
- [ ] 8.3 Run the full backend suite and frontend tests/build.
