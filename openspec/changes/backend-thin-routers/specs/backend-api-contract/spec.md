## ADDED Requirements

### Requirement: Canonical service-backed API routes
The API SHALL expose the approved routes from `docs/backend-design.md` section 8. Financial routes SHALL delegate business operations to user-scoped domain services and SHALL NOT expose the removed balance snapshot or token-refresh endpoints.

#### Scenario: Canonical collection requests
- **WHEN** a client requests the accounts, transactions, or import collection at its documented no-trailing-slash path
- **THEN** the API handles that path directly without a redirect
- **AND** no explicit trailing-slash alias is registered for transaction or import collections.

#### Scenario: Removed endpoints
- **WHEN** a client requests `/api/v1/balances` or `/api/v1/auth/refresh`
- **THEN** the API returns not found.

#### Scenario: User-scoped account and transaction access
- **WHEN** an authenticated user requests an account, transaction, import, or analytics result
- **THEN** all returned or mutated financial data is scoped to that user
- **AND** domain errors are returned through the shared domain error response shape.

### Requirement: Ledger balance endpoints
The API SHALL expose current balance and balance adjustment through account-scoped endpoints backed by the ledger services, with no balance snapshot endpoints.

#### Scenario: Read current account balance
- **WHEN** an authenticated user requests `GET /api/v1/accounts/{id}/balance` for an owned account
- **THEN** the response contains `account_id`, native `currency`, signed-ledger `balance`, and a UTC `as_of` timestamp for the current Jakarta day.

#### Scenario: Reject foreign account balance access
- **WHEN** an authenticated user requests a balance for an account they do not own
- **THEN** the API returns not found without disclosing the other user's account.

#### Scenario: Adjust a reported balance
- **WHEN** an authenticated user posts a decimal-string `reported_balance` to the owned account's balance-adjustments endpoint
- **THEN** the API delegates to the adjustment service and returns the signed adjustment transaction
- **AND** a zero difference creates no ledger row and returns HTTP 200 with a null response.

### Requirement: Signed transaction and transfer contract
The API SHALL accept positive transaction magnitudes, return signed ledger amounts, and pass an optional `Idempotency-Key` through to transaction and transfer services.

#### Scenario: Create ordinary income or expense
- **WHEN** an authenticated user creates an INCOME or EXPENSE with a positive amount
- **THEN** the service determines the ledger sign and the response exposes that signed amount.

#### Scenario: Replay an idempotency key
- **WHEN** the same user repeats a transaction or transfer with the same key and normalized payload
- **THEN** the API returns the original result
- **AND** when that key is reused with a different payload the API returns HTTP 422.

#### Scenario: Transfer with native amounts
- **WHEN** an authenticated user creates a same-currency transfer with one positive `amount` or a cross-currency transfer with positive `from_amount` and `to_amount`
- **THEN** the API delegates to the transfer service and returns the signed transfer group
- **AND** the transfer source alone stores the idempotency key.

#### Scenario: Delete transfer group
- **WHEN** an authenticated user deletes either transfer leg
- **THEN** the API deletes the complete transfer group atomically
- **AND** a fee row cannot be deleted independently.

### Requirement: Analytics and exchange-rate response contract
The API SHALL serialize money as decimal strings and return analytics and exchange-rate data from their domain services.

#### Scenario: Net-worth conversion
- **WHEN** an authenticated user requests net worth
- **THEN** each account includes its native balance and IDR balance
- **AND** each non-IDR account is converted exactly once
- **AND** stale conversion status is visible in the account result.

#### Scenario: Exchange rate response
- **WHEN** an authenticated user requests a currency pair
- **THEN** the response includes the pair, Decimal-string rate, fetch timestamp, cache status, and stale status
- **AND** an unavailable required rate is returned as HTTP 503.

### Requirement: Normalized import endpoint
The API SHALL accept the generic multipart import contract at `POST /api/v1/import` and return the normalized import result.

#### Scenario: BCA PDF import
- **WHEN** an authenticated user uploads a valid BCA PDF for an owned BCA account
- **THEN** the import service returns parsed, imported, duplicate, error, and error-detail counts
- **AND** includes a warnings array, which may contain a non-blocking overlap warning.

#### Scenario: Import validation failure
- **WHEN** an upload has an invalid type, exceeds the configured size limit, or cannot be parsed
- **THEN** the API returns a safe validation error and creates no invalid transaction rows.
