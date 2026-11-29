# Finku — Architecture Decisions

## Why These Choices Were Made
This document explains the reasoning behind key architectural decisions.
Written so future-me (or AI agents) understand the WHY, not just the WHAT.

---

## 1. Monorepo — One Repo, Two Apps

**Decision:** Single git repo with `/frontend` and `/backend` folders.

**Why:**
- Solo developer — no need for independent deployment pipelines
- One `git clone` for the entire project
- Docker Compose packages the frontend and backend for single-instance home-server deployment; see [Docker Deployment](#15-docker-deployment)
- Easier context switching between frontend and backend

**Trade-off:**
- If the project grows to a team, splitting repos is straightforward

---

## 2. SQLite (PostgreSQL Migration Not Yet Validated)

**Decision:** SQLite is the currently supported and tested database.

**Why SQLite:**
- Zero setup — just a file
- Perfect for 1-10 users
- Privacy-first — data stays on your machine
- SQLAlchemy provides a database abstraction, but changing database engines still requires compatibility and migration testing

**PostgreSQL status:**
- SQLAlchemy is used for database access, but PostgreSQL compatibility has not been validated.
- A PostgreSQL driver is not currently listed as a backend dependency.
- Do not assume changing `DATABASE_URL` alone is sufficient; driver support, migrations, and tests must be verified before using PostgreSQL.

**Why not PostgreSQL now:**
- Overkill for personal use
- Requires a running DB server
- More complex local setup

---

## 3. FastAPI over Django/Flask

**Decision:** FastAPI for the backend.

**Why:**
- Auto-generates Swagger UI at `/docs` — zero extra work
- Pydantic validation built-in — no manual request validation
- Async support out of the box
- Python type hints = self-documenting code
- Fast to build with, fast to run

**Why not Django:**
- Too much magic, too much boilerplate for an API
- ORM is less flexible than SQLAlchemy

**Why not Flask:**
- No built-in validation
- More manual wiring needed

---

## 4. JWT Auth — Stateless

**Decision:** JWT tokens, no server-side sessions.

**Why:**
- Stateless — no session storage needed
- Works well with SQLite (no Redis needed)
- Simple to implement with python-jose
- Future-ready for mobile app (same token works everywhere)

**Trade-off:**
- Can't invalidate tokens server-side without a blocklist
- Logout is "soft" — token stays valid until expiry
- Acceptable for personal use, fix in V2 if needed

---

## 5. Single Admin Registration (Strictly Invite-Only)

**Decision:** No public registration. Only admin (via `X-Admin-Key` header matching `ADMIN_SECRET_KEY`) can create users.

**Why:**
- Privacy-first — personal tool for family/friends only; strangers should not register
- Simple — no public registration flow, no email verification complexity
- The admin provisions users either directly via API or through the dedicated `/admin/create-user` UI with their secret key
- `ADMIN_SECRET_KEY` in `.env` guarantees you maintain full access control

---

## 6. user_id On Every Table

**Decision:** `user_id` FK on `accounts`, `transactions`, `balances`.

**Why not just on `accounts`:**
- Simpler queries — no JOIN needed to check ownership
- Safer — forgetting a JOIN leaks data vs explicit user_id filter
- More explicit — ownership visible directly on every model

**Why NOT on `transfer_pairs`:**
- `TransferPair` is a linking table connecting `from_transaction_id`, `to_transaction_id`, and optional `fee_transaction_id`
- Ownership is derived from linked transactions
- `Transaction.direction` (`OUT` / `IN`) identifies the sender vs receiver leg

---

## 7. Balance Snapshot & Dynamic Balance Calculation

**Decision:** Periodic balance snapshots + live transaction effect calculation.

**Why not pure transaction sums from day 1:**
- User has years of bank history before FinKu existed; summing from day 1 would be inaccurate
- E-wallets (OVO/GoPay) lack automated history export

**How it works:**
- When an account is created, its zero baseline snapshot is created atomically in the same database transaction using one `db.commit()` (timestamped at the Unix epoch). If either insert fails, neither record is persisted.
- When real balance snapshots are recorded (`POST /api/v1/balances`), they establish new reference points.
- The shared `compute_current_balance` service live-calculates each account balance from its latest snapshot and user-scoped transactions. `INCOME` and incoming transfers add; `EXPENSE` and outgoing transfers subtract.
- **Snapshot boundary rule:** transaction dates are date-only while snapshots have timestamps, so ordering within the snapshot's day is unknowable. The snapshot's date is evaluated in Indonesia's UTC+7 (WIB) timezone; naive database timestamps are interpreted as UTC. Only transactions dated strictly after that local calendar date affect the balance. Transactions before or on that date are ignored. The transaction UI warns, without blocking saves, when a transaction date is on or before the snapshot date of an involved account.
- Multi-currency reporting (`USD` and `IDR`) converts amounts to base currency (`IDR`) using the `exchangerate-api.com` provider and the exchange-rate cache before aggregation; if a USD conversion is required but no rate is available, the API returns HTTP 503 rather than using an invented rate.
- Fee transactions cannot be deleted directly. The user must delete the parent transfer instead.

---

## 8. PDF-Only Import (No CSV)

**Decision:** Parse bank statements as PDF only; skip CSV import for now.

**Why PDF-only:**
- Most Indonesian banks provide PDF as primary format (BCA, Jago, Seabank, OVO, GoPay)
- pdfplumber handles text-based PDFs reliably with coordinate-based word grouping
- Single format reduces parser complexity during MVP phase

**Current implementation:**
- BCA PDF parser is production-ready (`bca_pdf.py`)
- Unified `POST /import` endpoint dispatches to the correct parser via bank enum
- Import runs immediately after upload; there is no preview or confirmation step.
- Other bank parsers (Mandiri, Jago, Seabank) deferred until post-MVP

---

## 9. Jago Pockets — All Independent

**Decision:** Each Jago pocket is a separate `Account` with `type=POCKET`. Top-level accounts with optional `parent_id` hierarchy.

**Why:**
- Jago's "MyAssets" = sum of ALL pockets
- Each pocket has independent balance and transactions
- Net worth includes ALL pockets independently
- Transfers between pockets = internal transfer (`TRANSFER` type)

---

## 10. React + TanStack Query & Context State

**Decision:** TanStack Query for server state. Lightweight React Context for app-wide UI preferences. No Redux/Zustand.

**Why:**
- Finance data is server state — TanStack Query handles caching, refetching, and loading states seamlessly
- Only minimal client-side state is required:
  - Auth token → stored in localStorage
  - Theme (dark/light) → `useDarkMode` with CSS variables & localStorage
  - Display Currency → `CurrencyContext` (`IDR` vs `USD` toggle)

---

## 11. Design Language — Japanese Minimalism + Dark Mode

**Decision:** Japanese Minimalism as primary design language, with full dark mode support.

**Philosophy:**
- Ma (間) — deliberate negative space
- Wabi-sabi — honest, nothing unnecessary
- Numbers are the hero — clean typography makes figures immediately readable

**Colors:**
- Light: `#FAFAF8` background (washi paper tone)
- Dark: `#0F0D0B` background (sumi ink tone)
- Accent: `#C0392B` (torii gate red)
- Bank colors as subtle accents only

**Implementation:**
- Theme toggle in the shared AppShell header, immediately after the currency toggle, with instant transition and persistence
- Settings has no separate Appearance section; the shared theme control is available on mobile and desktop
- Dashboard global amount visibility clears per-section overrides; section controls can override the global setting afterward
- Clean responsive layout for both desktop and mobile viewports

---

## 12. Privacy-First Deployment

**Target:** Home server (Raspberry Pi / mini PC / NAS) or local network.

**Access options:**
- Local WiFi only → `192.168.x.x`
- Secure remote access via Tailscale VPN (zero-config, encrypted, private). Installing the PWA on phones requires HTTPS; Tailscale Serve is the recommended documented path for a private HTTPS endpoint.

**Security guardrails:**
- Rate limiting via slowapi (user-based and IP-based limiters)
- Negative-balance and insufficient-funds validation on transactions/transfers
- Deterministic idempotency hashes (`ref_id`) on writes to prevent duplicate events

---

## 13. Exchange Rate — exchangerate-api.com with 24h Cache

**Decision:** Fetch exchange rates from `exchangerate-api.com` and cache the most recently fetched currency pair in memory for up to 24 hours.

**Why this provider:**
- Provides a simple REST API for currency rates
- No API key is required by the current integration
- Avoids adding exchange-rate credentials to the local configuration

**Caching and failure strategy:**
- The backend keeps one in-memory cache slot for the latest fetched pair with a 24-hour TTL; it is not a per-pair cache.
- `force_refresh=true` requests a fresh rate even when the cache is still valid.
- If fetching fails, a cached rate for the requested pair is returned as stale and marked `is_stale: true`; if no matching cached rate exists, the API returns HTTP 503 rather than inventing a rate.
- The frontend indicates stale or unavailable rates and does not display a numeric conversion when no rate is available.
- The request to the external provider contains the source currency only; account, transaction, and balance data are not sent.

**Trade-off:**
- The in-memory cache resets when the server restarts.
- Rates are not guaranteed to be real-time; this is acceptable for personal finance tracking.

---

## 14. PWA — Shell-Only Caching

**Decision:** Use `vite-plugin-pwa` with `registerType: 'prompt'` to make the frontend installable while keeping updates under explicit user control.

**Caching boundary:**
- The service worker precaches only the app shell and static build assets needed to render it.
- API responses and financial data MUST NOT be stored in Cache Storage, IndexedDB, or persisted TanStack Query state. There is no API runtime-caching route or Background Sync queue.
- Client-side navigations use `/index.html` as the fallback, while `/api` paths are excluded.

**Update behavior:**
- A waiting service-worker update is announced without blocking the current page.
- The app applies the update and reloads only after the user selects the update action; it never silently reloads an active transaction form.

**Why:** Cached balances can look current even when stale. Keeping financial data out of browser caches ensures balances and transactions are fetched through the authenticated API rather than presented as a live snapshot from an old app session.

Offline UI, install banners, network-versus-auth error handling, and logout cleanup remain Phase 2 work; they do not justify caching financial data.

---

## 15. Docker Deployment

**Decision:** Deploy the frontend and backend with Docker Compose as a single backend instance using SQLite.

**Runtime layout:**
- `migrate` is a one-shot service that runs `alembic upgrade head` against the shared database volume before the backend starts.
- The database file lives at `/data/finku.db` on the named `finku-data` volume, not in an image layer. Use backups before destructive volume operations.
- The backend runs as a non-root user and is not published to the host. The nginx frontend is the only published service; it serves the SPA and proxies `/api/` and `/health` to the backend on the same origin.
- Compose waits for migration completion before starting the backend, and for backend health before starting the frontend.
- The production stack does not run `seed.py` or a development server.

**Secrets and configuration:**
- The root `.env` supplies the required `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_SECRET_KEY` values used for Compose interpolation. It is local-only; the committed `.env.example` leaves these values blank so Compose fails fast until configured.
- `backend/.env` contains backend runtime settings, including `ALLOWED_ORIGINS`. Never commit either populated `.env` file or bake secrets into an image.
- Configure the allowed browser origin to match the deployed origin.

**Why SQLite and one backend instance:**
- SQLite remains the supported and verified database for this personal home-server deployment; PostgreSQL driver, migrations, and behavior have not been validated, so moving to PostgreSQL is deferred.
- SQLite is not configured for multi-replica backend writes. Keep exactly one backend instance; do not scale or replicate it.

**Remote access:**
- Phone installation of the PWA requires HTTPS. `tailscale serve 8080` can provide a tailnet-only HTTPS URL for the published nginx port after Tailscale Serve and HTTPS are enabled for the tailnet.
- Tailscale configuration is not part of this repository's deployment. Do not expose backend port 8000 directly.
