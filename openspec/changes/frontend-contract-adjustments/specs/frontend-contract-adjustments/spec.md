## Purpose

Defines the frontend behavior required to consume the rewritten backend
contract while preserving the existing application layout and interaction
model.

## ADDED Requirements

### Requirement: Cookie-authenticated frontend session
The frontend SHALL use the HttpOnly auth cookie for authenticated requests
and SHALL NOT read or write bearer tokens in browser storage.

#### Scenario: Login establishes a cookie session
- **WHEN** a user submits valid credentials
- **THEN** the frontend sends the login request with credentials and navigates
  into the protected application without reading a token from the response.

#### Scenario: Unauthorized request redirects to login
- **WHEN** an authenticated request receives HTTP 401
- **THEN** the frontend redirects to `/login` without consulting browser storage.

#### Scenario: Logout clears server and query state
- **WHEN** a user logs out
- **THEN** the frontend calls the logout endpoint and clears cached auth/query
  state before redirecting to `/login`.

### Requirement: Canonical collection endpoints
The frontend SHALL call collection endpoints without trailing slashes.

#### Scenario: Accounts, transactions, and imports use canonical paths
- **WHEN** the frontend performs collection GET or POST requests
- **THEN** it uses `/api/v1/accounts`, `/api/v1/transactions`, and
  `/api/v1/import` without a trailing slash.

### Requirement: Signed transaction display
The frontend SHALL display signed transaction amounts by absolute magnitude
and SHALL color them according to the amount sign.

#### Scenario: Negative transaction row
- **WHEN** a transaction amount starts with `-`
- **THEN** the frontend displays its absolute value with expense styling.

#### Scenario: Positive transaction row
- **WHEN** a transaction amount does not start with `-`
- **THEN** the frontend displays its absolute value with income styling.

### Requirement: Retry-safe transaction creation
The frontend SHALL generate one UUID `Idempotency-Key` per create form open
and SHALL reuse it for transaction and transfer retries.

#### Scenario: Create request is pending
- **WHEN** a transaction or transfer create request is pending
- **THEN** the submit button remains disabled and the request includes the
  form-open UUID in the `Idempotency-Key` header.

### Requirement: Transfer request and response shape
The frontend SHALL send one positive amount for same-currency transfers and
both positive `from_amount` and `to_amount` values for cross-currency
transfers without sending an exchange rate.

#### Scenario: Same-currency transfer
- **WHEN** source and destination currencies match
- **THEN** the frontend sends `amount` only.

#### Scenario: Cross-currency transfer
- **WHEN** source and destination currencies differ
- **THEN** the frontend asks for both amounts and sends `from_amount` and
  `to_amount` without a rate.

### Requirement: Current account balance and adjustment
The frontend SHALL use current-balance and bank-reported adjustment endpoints
instead of balance snapshot endpoints.

#### Scenario: Record a bank balance
- **WHEN** a user records a bank-reported balance for an account
- **THEN** the frontend sends `reported_balance` to the account adjustment
  endpoint and refreshes balance-dependent query state.

### Requirement: Adjustment transaction support
The frontend SHALL recognize `ADJUSTMENT` transaction and category values and
SHALL display adjustment rows in the transaction list.

#### Scenario: Adjustment row is shown
- **WHEN** the API returns a transaction with type or category `ADJUSTMENT`
- **THEN** the frontend labels it `Penyesuaian saldo` and renders it in the
  transaction list.

### Requirement: Decimal exchange-rate handling
The frontend SHALL treat exchange rates as decimal strings and SHALL NOT
perform float arithmetic on money or rates.

#### Scenario: Currency conversion
- **WHEN** the frontend converts a string-valued amount using a string-valued
  exchange rate
- **THEN** it uses decimal-safe arithmetic and preserves string-valued money.

### Requirement: Structured API errors
The frontend SHALL read API errors from `{error, code, status_code, details}`
and SHALL NOT depend on the legacy `detail` field.

#### Scenario: Backend error is displayed
- **WHEN** an API request fails with the structured error body
- **THEN** the frontend displays the `error` message and preserves the
  structured error for interceptor handling.

### Requirement: Same-origin nginx compatibility
The frontend SHALL continue using same-origin `/api/` requests so cookie
authentication works through nginx without frontend proxy configuration
changes.

#### Scenario: Cookie request through nginx
- **WHEN** the browser sends an API request through the frontend origin
- **THEN** nginx forwards it to the backend and the auth cookie remains
  same-origin.
