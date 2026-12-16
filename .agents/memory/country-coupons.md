---
name: Country-scoped coupons
description: Country targeting rules for coupon rows shared by the app and Telegram bots.
---

Use only coupon rows owned by the effective `modirateur_id` whose comma-separated `country` codes contain the user's selected country. Ignore other marketers' rows and blank/global country rows. The bot's standalone `/coupons` command continues to use the bot owner's original marketer ID.

**Why:** the user wants product and offer coupon results isolated by both marketer and country, while preserving the existing `/coupons` command ownership behavior.

**How to apply:** resolve the request's effective marketer first, then filter coupons by that ID and country in shared app, web, and bot product/offer flows. Preserve coupon selection, amounts, and currency logic after filtering.
