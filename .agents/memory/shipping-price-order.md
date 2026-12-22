---
name: Shipping added after coupons
description: Shared pricing rule for product totals in the app and Telegram bots.
---

Coupons apply only to the product price. Select eligible coupons using the product price before shipping, calculate the discounted product amount, then add shipping to the final total. Do not apply coupons to shipping.

**Why:** the user specified that AliExpress shipping is not coupon-discountable and must only be added to the displayed final amount.

**How to apply:** use this order in shared product and offer pricing paths for both the app and bots. Add shipping only when its currency matches the final product amount; do not silently combine different currencies.
