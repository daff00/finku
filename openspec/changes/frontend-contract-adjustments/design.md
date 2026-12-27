## Context

The frontend is a React/TypeScript SPA using Axios, TanStack Query, and
React Router. The backend rewrite changes authentication, transaction
ledger semantics, transfer payloads, balance endpoints, and API errors.
The existing frontend services and hooks are the integration boundary.

## Goals / Non-Goals

**Goals:**

- Consume the rewritten backend contract with minimal file and behavior
  changes.
- Preserve existing UI structure and interaction patterns.
- Keep money values string-valued and avoid float arithmetic.

**Non-Goals:**

- Backend changes, migrations, or deployment work.
- Visual redesign or new frontend libraries.
- Frontend offline or PWA behavior.

## Decisions

### Authentication

Use `axios` `withCredentials` and remove all token storage/interceptor
headers. `useAuth` will query `/auth/me` directly; `ProtectedRoute` will
redirect on query error or missing user. Logout will call `/auth/logout`,
then clear TanStack Query state.

### Transaction and transfer payloads

Keep the existing create sheet and mutation hooks. Generate the UUID in the
sheet when it opens and pass it to the service header. Keep create requests
positive and string-valued. For cross-currency transfers, show a second
amount input and send both `from_amount` and `to_amount`; do not request or
store a rate.

### Signed display

Determine sign from the amount string (`"-"` prefix), display the absolute
string, and choose color/prefix from that sign. Avoid `Number(...)` arithmetic
for transaction amounts.

### Balance integration

Replace snapshot hooks with current-balance query/mutation hooks. The
existing settings account list will gain one record-balance action, using a
dialog in the settings page and the existing `Dialog`, `Input`, `Label`,
and `Button` components.

### Decimal-safe currency conversion

Extend the existing `currencyDisplay` formatter to accept string amounts and
string rates. Use integer/scale arithmetic inside that existing module for
conversion, without adding a library or a new file.

### API errors

The Axios interceptor will map `data.error` to `Error.message`. Components
will read `error.message` rather than legacy `response.data.detail`.

### Proxy

No nginx change is needed because `/api/` remains same-origin and the browser
will send the HttpOnly cookie with credentials.

## Risks / Trade-offs

- [Cross-currency form behavior changes] → Keep same-currency behavior and
  only reveal the destination amount when currencies differ.
- [Decimal-safe conversion is custom] → Keep it scoped to the existing
  currency formatter and test it with current currency-display cases.
- [Cookie auth requires same-origin deployment] → Document that
  `ALLOWED_ORIGINS` must contain the browser origin; current README already
  states this.
