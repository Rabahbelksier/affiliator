---
name: Cashback withdrawal retries
description: Business rules for retrying multiple cancelled cashback withdrawals.
---

When one user has multiple cancelled withdrawal rows for the same marketer bot, accept a retry, merge the prior order IDs and amounts with eligible new orders, update the most recent cancelled row with the new withdrawal details, and delete the extra cancelled rows in the same transaction. Treat identical order sets as one logical withdrawal for totals and user-facing details.

**Why:** the user chose one canonical payment row to prevent an external system from treating duplicate rows as separate withdrawals, while avoiding duplicate accounting.

**How to apply:** preserve transactional row locking, retain and update one cancelled row, remove only the other matched cancelled rows, deduplicate duplicate order sets when computing balances, and leave unrelated users' or marketers' rows untouched.
