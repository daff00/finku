## ADDED Requirements

### Requirement: Current account balance is derived from signed ledger rows
The service layer SHALL provide one account-balance calculation that scopes
rows to the owner, sums signed amounts in native currency, quantizes to cents,
and excludes future-dated rows from current balance.

#### Scenario: Current balance uses signed rows
- **WHEN** a user requests an account's current balance
- **THEN** the service returns the sum of that user's rows for the account
- **AND** rows dated after the Jakarta current date are excluded.

#### Scenario: Balance query is user scoped
- **WHEN** an account ID belongs to another user
- **THEN** its balance is not returned or used for validation.

### Requirement: Account and transaction services enforce atomic current-funds rules
Account, transaction, transfer, and balance-adjustment mutations SHALL flush
their changes, recompute affected current balances, and roll back when a
business rule fails. Insufficient-funds validation SHALL check current balance
only.

#### Scenario: Expense exceeds current funds
- **WHEN** a user's signed expense would make the current balance negative
- **THEN** the service rolls back the mutation and raises an insufficient-funds
  domain error.

#### Scenario: Backdated mutation is checked against current funds
- **WHEN** a backdated mutation is applied
- **THEN** the resulting current balance is validated
- **AND** historical intermediate balances are not replayed for validation.

#### Scenario: Failed mutation leaves no partial rows
- **WHEN** a mutation fails a post-flush business rule
- **THEN** the service rolls back all rows changed by that mutation.

### Requirement: Balance adjustments reconcile a reported native balance
The service layer SHALL create an ADJUSTMENT equal to the reported account
balance minus the current ledger balance and SHALL not treat adjustments as
income or expense.

#### Scenario: Bank-reported balance differs from ledger
- **WHEN** the user records a reported native-currency balance
- **THEN** one signed ADJUSTMENT brings the account to that balance.

### Requirement: Transfers store both native legs in one group
The transfer service SHALL create two signed transfer rows in one group and
an optional negative expense fee row in that group. Cross-currency transfers
SHALL use both user-supplied native amounts and SHALL NOT request or store an
exchange rate.

#### Scenario: Same-currency transfer
- **WHEN** the user requests a transfer between same-currency accounts
- **THEN** the source amount is negative and destination amount is positive
- **AND** the two transfer amounts sum to zero.

#### Scenario: Cross-currency transfer
- **WHEN** the user requests a transfer between different-currency accounts
- **THEN** the service stores the source and destination amounts supplied by
  the user in their respective native currencies
- **AND** it does not calculate or persist a transfer rate.

#### Scenario: Transfer replay uses source key only
- **WHEN** a transfer is retried with the same user, idempotency key, and
  normalized payload
- **THEN** the original transfer result is returned without creating rows
- **AND** the key is stored only on the source row.

#### Scenario: Transfer key is reused with another payload
- **WHEN** a user reuses a transfer idempotency key with a different payload
- **THEN** the service raises a validation domain error with status 422.

### Requirement: Net worth converts each native account balance once
The analytics service SHALL derive each active account balance through the
ledger service and convert each non-IDR account exactly once to IDR before
summing net worth.

#### Scenario: USD native and IDR values are returned
- **WHEN** a USD account has a native balance and a usable USD-to-IDR rate
- **THEN** analytics preserves the native USD balance
- **AND** includes exactly one converted IDR value in net worth.

#### Scenario: Required exchange rate is unavailable
- **WHEN** no usable cached or provider rate exists for a required conversion
- **THEN** the service raises the exchange-rate-unavailable domain error
- **AND** does not invent a fallback rate.

### Requirement: Exchange-rate service owns pair caching and Decimal conversion
The exchange-rate service SHALL parse and cache provider rates as Decimal
values by currency pair, return stale matching cached data on provider
failure, and fail explicitly when no matching rate is available.

#### Scenario: Provider succeeds
- **WHEN** a valid rate is returned for a requested currency pair
- **THEN** it is cached and returned as a Decimal value.

#### Scenario: Provider fails with matching cached rate
- **WHEN** the provider fails and a matching cached rate exists
- **THEN** the stale cached value is returned and marked stale.

### Requirement: BCA imports enforce limits and stable row identity
The import service SHALL accept only a BCA PDF of an allowed type and size,
deduplicate each normalized statement row by stable SHA-256 identity, and
report a non-blocking overlap warning when PDF rows already exist in the
statement period.

#### Scenario: Unsupported or oversized upload
- **WHEN** the uploaded content is not a PDF or exceeds the configured
  10 MiB limit
- **THEN** the service rejects it before parsing.

#### Scenario: Re-imported row is skipped
- **WHEN** a row with an existing source-row identity is imported again
- **THEN** the existing row is not duplicated and is counted as a duplicate.

#### Scenario: Identical rows in one statement remain distinct
- **WHEN** a statement contains repeated normalized rows without usable
  running-balance values
- **THEN** occurrence ordinals produce distinct source-row identities.

#### Scenario: Statement period overlaps existing PDF rows
- **WHEN** PDF transactions already exist for the account within the statement
  period
- **THEN** the result includes a clear overlap warning
- **AND** import continues with hash-based duplicate handling.
