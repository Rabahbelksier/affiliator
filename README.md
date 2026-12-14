# Multi-Tenant AliExpress Affiliate Platform

A centralized multi-tenant AliExpress affiliate platform enabling multiple independent affiliate marketers to operate simultaneously via:

1. **Centralized Python/FastAPI Backend (`backend/`)** — Shared product parsing, AliExpress Open Platform API signing, external scraping fallback, authoritative `offresupdate` coupon matching, multi-layer 24h caching, independent subscription fallback (`Africa/Algiers`), request counters & rollovers, and a 30-second Telegram multi-bot manager.
2. **Dynamic Marketer Landing Pages (`artifacts/landing-pages/`)** — Shared responsive Arabic (RTL) / English (LTR) landing page template at `/{modirateur_id}` with Section 6.3 dual-expiry fallback and graceful "available soon" handling for missing app/bot links.
3. **Expo Mobile Application (`artifacts/mobile-app/`)** — Android/Expo React Native app with first-launch onboarding and exactly four screens (`Home`, `Product Details`, `Offer Details`, `Favorites`) faithfully matching the supplied UI designs, with local offline Favorites snapshots and EAS Build configuration.

---

## Architecture Overview

```text
├── backend/                          # Centralized Python 3.12 + FastAPI backend (Railway-ready)
│   ├── main.py                       # FastAPI app, lifespan, schema verify, scheduler, bot manager
│   ├── config.py                     # Environment settings (Africa/Algiers timezone, TTLs)
│   ├── db/
│   │   ├── pool.py                   # asyncpg pool for Supabase PostgreSQL (PgBouncer compatible)
│   │   ├── schema_manager.py         # Safe startup schema inspection & idempotent migrations
│   │   └── repositories.py           # Queries preserving exact Ali Affiliate table/column names
│   ├── migrations/
│   │   ├── 001_initial_schema.sql
│   │   └── 002_ensure_offers_modinateur_id.sql
│   ├── services/                     # Single shared source of truth (zero bot/app duplication)
│   │   ├── url_parser.py             # URL validation, product ID extraction, hop-by-hop redirects
│   │   ├── aliexpress_api.py         # HMAC-SHA256 signing, EN product details, 8 affiliate offers
│   │   ├── scraper.py                # External BOT_SCRAPE_URL fallback (title & image only)
│   │   ├── coupons.py                # Authoritative offresupdate coupon selection algorithm
│   │   ├── cache.py                  # Multi-layer 24h TTL cache with targeted invalidation
│   │   ├── subscription.py           # Independent app/bot/landing fallback in Africa/Algiers
│   │   ├── product_service.py        # Shared product processing orchestrator
│   │   ├── offer_service.py          # Shared offers_modinateur service (Seller_coupon only here)
│   │   ├── template_renderer.py      # Shared template placeholder renderer
│   │   ├── scheduler.py              # APScheduler daily/monthly rollovers (no extra DB table)
│   │   └── security.py               # Fernet credential cipher, PBKDF2 hashing, log redaction
│   ├── telegram_bots/
│   │   ├── manager.py                # 30s polling multi-bot lifecycle manager
│   │   └── handlers.py               # /start onboarding, per-user async queue, Top Offers nav
│   ├── routers/                      # /api/v1/health, /api/v1/app/*, /api/v1/landing/*
│   ├── tests/test_platform.py        # Full 25-scenario pytest suite
│   ├── Dockerfile                    # Railway Docker build
│   ├── railway.toml                  # Railway deployment configuration
│   ├── Procfile
│   ├── requirements.txt
│   └── .env.example
├── artifacts/
│   ├── landing-pages/                # Dynamic /{modirateur_id} Arabic/English landing pages
│   ├── mobile-app/                   # Expo React Native mobile app (4 screens + onboarding)
│   └── api-server/                   # Replit /api proxy forwarding /api/v1/* to FastAPI
```

---

## Supabase Connection & Safe Schema Management

1. Set `SUPABASE_DATABASE_URL` to your Supabase PostgreSQL connection string (Transaction Pooler port `6543` or Direct port `5432`; `statement_cache_size=0` is configured automatically for PgBouncer compatibility).
2. On startup, `backend/db/schema_manager.py`:
   - Inspects `information_schema.columns` in `public`.
   - Applies versioned idempotent SQL migrations in `backend/migrations/` (`CREATE TABLE IF NOT EXISTS` and safe `offers_modinateur.id` addition only when missing).
   - **Never** drops, replaces, truncates, recreates, or renames existing Ali Affiliate tables or columns.
   - Reports any schema discrepancy in logs and `/api/v1/health`.

### Rollover Scheduler Limitation (Section 21)
Per specification, no separate rollover tracking table or column is added to Supabase. Daily (`00:00 Africa/Algiers`) and monthly (day 1 `00:00 Africa/Algiers`) counter rollovers run in-process via `APScheduler` with in-memory idempotency guards. If the backend process is down at the exact midnight boundary, a missed rollover cannot be automatically reconstructed on restart.

---

## Deploying the Complete Application to Railway

The Railway IaC definition in `.railway/railway.ts` creates exactly two runtime services:

1. **Core Platform** — FastAPI, Telegram bot manager, scheduler, and the Expo web build.
2. **Landing Pages** — the Vite landing-page application, which calls the Core Platform API.

The Express `@workspace/api-server` proxy is not deployed in this two-service layout; the two frontends call FastAPI directly. The native Android APK/AAB is still built separately with Expo EAS and points to the Core Platform URL.

### Apply the Railway service definition

Do **not** create the Railway project with the automatic GitHub-import flow: that flow discovers every `package.json` in this pnpm workspace and creates eight service cards. The `.railway/railway.ts` file is applied explicitly with Railway's CLI instead.

Create an empty Railway project without connecting the repository. From the repository root, install the Railway CLI, sign in, and link the empty project:

```bash
pnpm install --frozen-lockfile
npm install -g @railway/cli
railway login
railway link
railway config plan
```

The plan should list only **Landing Pages** and **Core Platform**. If it lists eight package services, stop and check that you linked the empty project and that the CLI found `.railway/railway.ts`. When the plan is correct, apply it:

```bash
railway config apply
```

The IaC file connects both services to the GitHub repository. For an existing Railway project that already contains eight service records, review the plan carefully; do not apply changes that would delete resources until you confirm those resources have no data or volumes. The safest path is to use a new empty project.

### Configure service variables

In the **Core Platform** service, add the following in Railway Variables (never commit their values):

- `SUPABASE_DATABASE_URL`
- `BOT_SCRAPE_URL`
- `SCRAPE_API_KEY`
- `ENABLE_TELEGRAM_BOTS=true`
- `ENABLE_SCHEDULER=true`
- `ENCRYPTION_KEY` (optional; keep the same value if existing credentials were encrypted with it)
- `API_AUTH_TOKEN` (optional)

Generate a public domain for **Core Platform**, then add this build variable to **Landing Pages**:

```text
VITE_API_BASE_URL=https://<Core-Platform-domain>
```

`PORT` is supplied by Railway. The Expo web app uses the Core Platform origin for API calls, and FastAPI serves its static export from the same service.

### Verify deployment

- Open `https://<Core-Platform-domain>/api/v1/health`; confirm `database_connected` and `schema_healthy` are `true`.
- Open `https://<Core-Platform-domain>/`; this serves the Expo web app.
- Open the Landing Pages service domain; it should load marketer pages and fetch data from the Core Platform API.
- Build the native Android app separately with Expo EAS and set `EXPO_PUBLIC_API_URL` to the Core Platform domain.

---

## Building Marketer-Specific Android APKs (Expo EAS Build)

Before each marketer-specific build:
1. Update `MODIRATEUR_ID` in `artifacts/mobile-app/constants/marketerConfig.ts`.
2. Update `name`, `android.package`, and `icon` in `artifacts/mobile-app/app.json`.
3. Set `EXPO_PUBLIC_API_URL` to your Railway backend URL (e.g. `https://your-backend.up.railway.app`).
4. Build with your Expo account using `artifacts/mobile-app/eas.json` (`preview` profile produces an Android APK; `production` produces an AAB).

---

## Running Tests

```bash
# Run the full 25-scenario backend test suite
python3 -m pytest backend/tests/test_platform.py -v

# Run full TypeScript checks across all workspace packages
pnpm run typecheck
```
