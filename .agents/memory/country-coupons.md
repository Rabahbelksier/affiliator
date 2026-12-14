---
name: Country-scoped coupons
description: Country targeting rules for coupon rows shared by the app and Telegram bots.
---

Use only coupon rows whose comma-separated `country` codes contain the user's selected country. Ignore blank/global coupon rows, even if no country match exists.

**Why:** the user explicitly chose to ignore global coupons always.

**How to apply:** filter coupon retrieval by country in every shared app/bot product and offer-details request. Preserve existing coupon selection and amount calculation after filtering.
