---
name: AliExpress tracking errors
description: When tracking ID errors are logged and cleared for marketer API calls.
---

Keep AliExpress API errors in the marketer's error log as separate lines, deduplicating equivalent messages only within one incoming product/offer request. Still retry every distinct API operation independently with tracking ID `default`; different source URLs need their own affiliate-link responses. AliExpress can return business errors inside a method-specific `*_response.resp_result` even when HTTP status is 200; inspect `resp_code` and `resp_msg` as well as the top-level `error_response`. A successful affiliate-link response may use `resp_msg: "Call succeeds"` with `resp_code: 200`; treat it as success, not as an error. A request that retries with tracking ID `default` may recover the operation, but it does not prove the marketer's own tracking ID was corrected. Clear tracking-ID error lines only after an API request succeeds using that marketer's original app or bot tracking ID, and preserve unrelated API errors.

**Why:** The user clarified that fallback success must not hide a still-invalid tracking ID; success on the original ID is the signal that the marketer fixed it. Parallel offer calls repeat the same error within one user action, so storing every occurrence creates noisy logs without changing which individual link needs retry.

**How to apply:** Share a request-scoped error collector across concurrent details, shipping, and link calls; deduplicate equivalent messages in that scope only. Parse method-level results, recognize `Call succeeds`, retry each failed API operation with `default`, and clear tracking errors only on original-ID success.
