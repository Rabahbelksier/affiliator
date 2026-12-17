# Multi-Tenant AliExpress Affiliate Platform

Centralized multi-tenant AliExpress affiliate platform powering independent marketer Telegram bots, Expo Android applications, and dynamic landing pages from one Python/FastAPI backend connected to Supabase PostgreSQL.

## Run & Operate

- `FastAPI Backend` workflow — runs `uvicorn backend.main:app --host 0.0.0.0 --port 8000` (centralized backend, Telegram multi-bot manager, and `Africa/Algiers` rollover scheduler)
- `artifacts/api-server: API Server` — proxies `/api/v1/*` to the local FastAPI backend on port 8000
- `artifacts/landing-pages: web` — dynamic Arabic/English marketer landing pages served at `/` and `/:utilisateur` (legacy `modirateur_id` URLs remain supported)
- `artifacts/mobile-app: expo` — Expo mobile application with first-launch onboarding, 4 screens, and browser marketer aliases at `/:utilisateur`
- `python3 -m pytest backend/tests/test_platform.py -v` — run the 25-scenario backend test suite
- `pnpm run typecheck` — full TypeScript check across all packages
- Required secrets: `SUPABASE_DATABASE_URL`, `BOT_SCRAPE_URL`, `SCRAPE_API_KEY`

## Architecture Decisions

- **Single shared backend**: All AliExpress URL parsing, API signing (`target_language="EN"`), 8-offer affiliate generation, external scraping fallback, authoritative `offresupdate` coupon matching, multi-layer 24h caching, and request counters live once in `backend/services/` and are shared by Telegram bots, Expo apps, and landing pages.
- **Independent subscriptions (`Africa/Algiers`)**: `subscription_app` and `subscription_bot` fall back independently to default marketer `"00000"` without modifying users' original `modirateur_id`. Landing pages fall back to `"00000"` only when both subscriptions are expired.
- **Shared Supabase schema preservation**: All exact column names (`telegram_teken`, `bot_traking_id`, `app_traking_id`, `Seller_coupon`, `requests_lastmonth`) are preserved verbatim; startup inspection never drops, truncates, or renames existing tables.
- **Marketer URL aliases**: The optional `modirateur.utilisateur` field identifies the marketer in browser URLs; backend operations continue using the canonical `modirateur_id`, and old ID URLs remain valid.
- **Separate web app destination**: `modirateur.link_app_web` stores the browser app URL independently from the APK URL in `link_app`; landing pages expose them as separate buttons.
- **Offline Favorites**: Full offer/product snapshots remain local in `AsyncStorage` and work offline; only the per-install offer favorite state syncs to maintain the `offers_modinateur.favorit` aggregate, and favorites are not wiped on country/language changes.

## Change Scope

- Preserve existing feature logic and the current project structure.
- Implement only requested mobile-app changes and the backend/API/schema support they require; do not change unrelated product surfaces.
- Keep code organized and avoid unnecessary duplication.
