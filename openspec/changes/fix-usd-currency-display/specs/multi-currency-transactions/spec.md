## ADDED Requirements

### Requirement: Net-worth account balances expose native and IDR values
The net-worth response SHALL return each account's balance in its native amount and currency separately from its IDR-converted balance. The net-worth total SHALL be the sum of the IDR-converted account balances.

#### Scenario: USD account balance is returned in both currencies
- **WHEN** a USD account has a current balance and the USD-to-IDR rate is available
- **THEN** its response includes the native USD amount, `USD` currency, and the converted IDR amount as separate values
- **AND** the response total equals the sum of all account IDR amounts

#### Scenario: IDR account balance is returned in both currencies
- **WHEN** an IDR account has a current balance
- **THEN** its response includes the native IDR amount, `IDR` currency, and the same amount as its IDR-converted value

#### Scenario: USD conversion rate is unavailable for net worth
- **WHEN** a net-worth request includes a USD account and no usable exchange rate is available
- **THEN** the API returns HTTP 503 rather than returning an invented IDR amount

## MODIFIED Requirements

### Requirement: Global currency selection
The system SHALL provide a single user-visible currency preference that is shared across the app and used consistently for calculations, formatting, and transaction presentation.

#### Scenario: User switches currency from IDR to USD
- **WHEN** a user toggles the currency preference from IDR to USD
- **THEN** visible amounts across the app update to USD formatting using the current exchange rate
- **AND** each Dashboard account balance is formatted from its native amount when that amount is USD, or converted once from its IDR amount when that amount is IDR

#### Scenario: User returns to IDR view
- **WHEN** a user toggles the currency back to IDR
- **THEN** amounts are displayed again in local currency format without retaining stale conversion assumptions

#### Scenario: Net worth reflects the active reporting currency
- **WHEN** the user changes the app display currency
- **THEN** net worth and account totals are recalculated in that display currency from the native account balances rather than from raw mixed-currency values
- **AND** the IDR net-worth total is shown directly in IDR mode or converted once to USD in USD mode

#### Scenario: Stored values remain source-native
- **WHEN** the app display currency changes
- **THEN** the underlying stored transaction and balance values are unchanged and only the presentation layer is converted

### Requirement: Correct currency conversion semantics
The system SHALL preserve the original transaction currency in the stored value and convert only at display time when the app is showing a different display currency.

#### Scenario: USD transaction remains USD in storage
- **WHEN** a user creates a transaction with a USD amount of 20
- **THEN** the stored transaction keeps its original currency metadata and is not silently reinterpreted as IDR or converted twice

#### Scenario: Display converts only once
- **WHEN** the app is in USD display mode
- **THEN** the transaction remains shown as 20.00 USD without dividing by the exchange rate again

#### Scenario: Switching to IDR display converts from source currency
- **WHEN** the app currency toggles to IDR while a USD transaction is displayed
- **THEN** the value is converted from the transaction's source currency into IDR for display and the underlying source value remains unchanged

#### Scenario: Reporting totals never sum raw mixed values
- **WHEN** an account balance or transaction total is combined across currencies for reporting
- **THEN** each amount is converted into the selected reporting currency before aggregation

### Requirement: Exchange-rate status is visible during currency conversion
The application SHALL make stale or unavailable exchange-rate status visible wherever the shared currency-display experience is used, and SHALL NOT present an unavailable conversion as a numeric amount.

#### Scenario: Stale rate is used for display conversion
- **WHEN** the API returns a cached exchange rate marked stale
- **THEN** the application displays a small `kurs lama` indicator

#### Scenario: No rate is available for display conversion
- **WHEN** no exchange rate is available
- **THEN** the application displays a small `kurs tidak tersedia` indicator and does not render a converted numeric amount

#### Scenario: Net-worth conversion is unavailable
- **WHEN** USD display requires converting the IDR net-worth total and no usable rate is available
- **THEN** the existing unavailable-rate indicator remains visible and the net-worth display does not show a fabricated numeric conversion

#### Scenario: Net-worth analytics returns unavailable
- **WHEN** the net-worth API returns HTTP 503 because a required exchange rate is unavailable
- **THEN** the Dashboard does not replace the missing net-worth or account balances with zero amounts
- **AND** the existing unavailable-rate indicator remains visible
