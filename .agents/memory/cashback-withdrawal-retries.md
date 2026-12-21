---
name: Cashback withdrawal retries
description: Business rules for retrying multiple cancelled cashback withdrawals.
---

When one user has multiple cancelled withdrawal rows for the same marketer bot, accept a retry and update every cancelled row in place with the same new withdrawal details. Merge the prior order IDs and amounts with eligible new orders, and treat identical order sets as one logical withdrawal for totals and user-facing details.

**Why:** the user requires existing cancelled rows to be reused rather than rejecting a retry or creating another row, while avoiding duplicate accounting.

**How to apply:** preserve transactional row locking, set all reused rows consistently, deduplicate duplicate order sets when computing balances and presenting identical withdrawal records, and leave unrelated users' or marketers' rows untouched.
