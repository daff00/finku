## 1. Target models

- [x] 1.1 Update `models.py` for signed transactions, ADJUSTMENT type/category,
  transfer groups, dedup columns, token version, and target constraints.
- [x] 1.2 Remove old balance, transfer-pair, direction, ref-id, and original
  metadata model paths.

## 2. Alembic migration

- [x] 2.1 Add one SQLite batch-mode migration with preflight report.
- [x] 2.2 Preserve old balances through opening adjustments and remove old
  balance/transfer-pair tables and columns.
- [x] 2.3 Resolve duplicate active account names before adding the partial
  unique index.

## 3. Verifier

- [x] 3.1 Expand the verifier with independent row, income, expense, net
  transfer, group, opening-adjustment, and USD native/IDR checks.
- [x] 3.2 Add fixture migration tests and deliberate-corruption failures.

## 4. Verification

- [x] 4.1 Run the migration on temporary fixture databases only.
- [x] 4.2 Run the full backend suite and document schema-coupled skips/xfails.
- [x] 4.3 Run strict OpenSpec validation.

## 5. Pending for step 3

- [ ] 5.1 `get_current_user` compares token_version with users.token_version.
- [ ] 5.2 Origin validation middleware checks allowed origins for write
  requests and skips safe methods.
- [ ] 5.3 Admin key uses `hmac.compare_digest`.
- [ ] 5.4 Remove `auth_utils.py` compatibility facade.

## Step 3 exit criteria

- [ ] Every module currently skipped by `pytest.skip(...,
  allow_module_level=True)` is re-enabled against the new contract or
  replaced by an equivalent test module. No test is deleted without a stated
  reason in the change.
- [ ] The BCA -> Cash 400,000 characterization case is live again and passes
  against the new ledger contract.
- [ ] The USD display/net-worth case is live again and verifies native USD and
  IDR values.
- [ ] The negative-expense case is a normal test with no xfail. It verifies
  rejection at both the service boundary and the database CHECK level.
- [ ] The full backend suite is green with no module-level skips and no
  expected-failure markers for schema-coupled behavior.
