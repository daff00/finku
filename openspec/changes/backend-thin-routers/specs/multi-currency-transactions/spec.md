## REMOVED Requirements

### Requirement: Expose transaction transfer direction
**Reason**: The target ledger stores transfer direction in the signed amount and transfer-group membership; the `direction` field is removed.
**Migration**: Interpret negative transfer rows as outgoing and positive transfer rows as incoming.

## MODIFIED Requirements

### Requirement: Net-worth account balances expose native and IDR values
The net-worth response SHALL return each account's balance in its native amount and currency separately from its IDR-converted balance. The net-worth total SHALL be the sum of the IDR-converted account balances, and each non-IDR account SHALL be converted exactly once. A stale conversion SHALL be marked in that account's response.

#### Scenario: USD account balance is returned in both currencies
- **WHEN** a USD account has a current balance and the USD-to-IDR rate is available
- **THEN** its response includes the native USD amount, `USD` currency, and converted IDR amount as separate decimal strings
- **AND** the response total equals the sum of all account IDR amounts.

#### Scenario: IDR account balance is returned in both currencies
- **WHEN** an IDR account has a current balance
- **THEN** its response includes the native IDR amount, `IDR` currency, and the same amount as its IDR-converted value
- **AND** no exchange-rate lookup is needed for that account.

#### Scenario: USD conversion rate is unavailable for net worth
- **WHEN** a net-worth request includes a USD account and no usable exchange rate is available
- **THEN** the API returns HTTP 503 rather than returning an invented IDR amount.

#### Scenario: Stale rate is used for net worth
- **WHEN** the exchange-rate service returns a cached stale rate for an account
- **THEN** that account's net-worth result marks the conversion as stale.

## ADDED Requirements

### Requirement: Transfer requests use account-native amounts
The API SHALL accept one positive `amount` for same-currency transfers and positive `from_amount` and `to_amount` for cross-currency transfers. It SHALL derive signed ledger rows and SHALL NOT accept a transfer exchange rate.

#### Scenario: Same-currency transfer
- **WHEN** an authenticated user transfers between accounts with the same currency
- **THEN** the request supplies one amount and the source and destination ledger rows have opposite signs.

#### Scenario: Cross-currency transfer
- **WHEN** an authenticated user transfers between accounts with different currencies
- **THEN** the request supplies both account-native amounts and each signed row retains its account's currency.

#### Scenario: Transfer amount shape mismatch
- **WHEN** a request supplies a same-currency pair of amounts, a cross-currency single amount, or an exchange rate
- **THEN** the API rejects the request with HTTP 422 and creates no ledger rows.
