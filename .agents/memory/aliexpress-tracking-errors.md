---
name: AliExpress tracking errors
description: When tracking ID errors are logged and cleared for marketer API calls.
---

Keep AliExpress API errors in the marketer's error log as separate lines. A request that retries with tracking ID `default` may recover the operation, but it does not prove the marketer's own tracking ID was corrected. Clear tracking-ID error lines only after an API request succeeds using that marketer's original app or bot tracking ID, and preserve unrelated API errors.

**Why:** The user clarified that fallback success must not hide a still-invalid tracking ID; success on the original ID is the signal that the marketer fixed it.

**How to apply:** Use the original tracking ID for normal calls, retry only the failed request with `default`, and clear tracking errors only on original-ID success.
