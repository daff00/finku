## 1. Core foundation

- [x] 1.1 Add core config fields for auth cookie lifetime and secure mode.
- [x] 1.2 Add `core/money.py` with Decimal and cent-quantization helpers.
- [x] 1.3 Add `core/time.py` with UTC and Asia/Jakarta helpers.
- [x] 1.4 Add `core/query.py` with scoped-query and pagination helpers.
- [x] 1.5 Add `core/errors.py` with domain exceptions and one handler.

## 2. Security

- [x] 2.1 Replace python-jose with PyJWT using uv.
- [x] 2.2 Add PyJWT encoding/decoding and token-version validation.
- [x] 2.3 Add HttpOnly cookie creation and clearing primitives.
- [x] 2.4 Keep `core/auth_utils.py` as a compatibility facade.

## 3. Verification

- [x] 3.1 Add focused core tests for config, money, time, query, errors,
  PyJWT, cookie settings, and token-version validation.
- [x] 3.2 Recreate the local `.venv` with Python 3.12.
- [x] 3.3 Run `uv audit --locked --python-version 3.12 --no-dev` and triage
  findings by runtime reachability.
- [x] 3.4 Run the full backend suite, including characterization tests.
- [x] 3.5 Run strict OpenSpec validation for `backend-core-rewrite`.
