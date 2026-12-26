---
name: Bot template-driven product fetching
description: Keep bot AliExpress API requests limited to the placeholders in each message template.
---

Telegram bot product requests should fetch only the AliExpress detail fields, offer links, and shipping data required by the message template. Configured callback buttons fetch missing data on demand and show a temporary loading message only while they do so. Keep the shared product service's default behavior complete for the app.

**Why:** The bot and app share product services and caches, so selective bot requests must not leave the app with incomplete product data.

**How to apply:** When changing product placeholders or AliExpress request fields, update the centralized template-requirements mapping and preserve field-coverage metadata in caches; do not make the app opt into bot-only selective behavior.
