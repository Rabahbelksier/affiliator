---
name: Railway-only backend runtime
description: Deployment constraint for preventing duplicate backend and Telegram bot processes.
---

Keep the Supabase connection variable disabled in Replit so its local backend and Telegram bot manager do not start alongside production. Railway is the production runtime for the backend and bots.

**Why:** the user intentionally operates the backend and bots through Railway to avoid duplicate processes in Replit.

**How to apply:** do not restore `SUPABASE_DATABASE_URL` in Replit or start the Replit backend and bot workflows when diagnosing production. Verify that the exact variable exists in Railway Variables.
