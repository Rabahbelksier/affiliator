---
name: Country-derived currency
description: Product currency behavior shared by the Expo app and Telegram bots.
---

Derive price currency from the selected country code at request time. Do not add a separate currency column or persist currency in user settings; the country determines it.

**Why:** the user stated that currency belongs to the selected country and should not be stored in the database.

**How to apply:** pass the country-derived currency as AliExpress `target_currency` for product pricing. Keep bot and app behavior on the shared backend path.

Keep coupon values and thresholds exactly as stored; do not apply exchange-rate conversion when country price currency changes.

**Why:** the user chose to keep stored coupon amounts unchanged rather than converting them from USD.

**How to apply:** continue existing coupon selection/subtraction using stored numeric values while product prices use the country's AliExpress currency.
