## 1. Authentication

- [ ] 1.1 Replace token storage/interceptor behavior with cookie credentials
  and structured 401 redirect handling.
- [ ] 1.2 Make login, auth query, logout, and protected-route behavior
  cookie-based.

## 2. Contract paths and errors

- [ ] 2.1 Remove trailing slashes from account, transaction, and import
  collection calls.
- [ ] 2.2 Consume the structured API error body in the interceptor and
  affected components.

## 3. Ledger display and types

- [ ] 3.1 Update frontend types for signed amounts, transfer groups, fee rows,
  ADJUSTMENT, and current-balance responses.
- [ ] 3.2 Display signed transaction amounts by absolute magnitude and sign
  color in transaction and dashboard lists.

## 4. Transaction and transfer forms

- [ ] 4.1 Generate one UUID per create-form open and send it as
  `Idempotency-Key`.
- [ ] 4.2 Send positive create/edit amounts and same/cross-currency transfer
  payloads without exchange-rate fields.

## 5. Balances

- [ ] 5.1 Replace snapshot balance service/hooks with current-balance and
  bank-reported adjustment calls.
- [ ] 5.2 Add the settings account action for recording a bank-reported
  balance and refresh dependent queries.

## 6. Currency and validation

- [ ] 6.1 Update exchange-rate types and decimal-safe currency formatting.
- [ ] 6.2 Run build, lint, test, and inspect the final diff.
