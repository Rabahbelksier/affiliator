---
name: AliExpress tracking errors
description: When tracking ID errors are logged and cleared for marketer API calls.
---

Keep distinct AliExpress API errors as separate lines in the marketer's error log, but deduplicate equivalent messages across requests as well as within one incoming product/offer request. Still retry every distinct API operation independently with tracking ID `default`; different source URLs need their own affiliate-link responses. AliExpress can return business errors inside a method-specific `*_response.resp_result` even when HTTP status is 200; inspect `resp_code` and `resp_msg` as well as the top-level `error_response`. A successful affiliate-link response may use `resp_msg: "Call succeeds"` with `resp_code: 200`; treat it as success, not as an error. A request that retries with tracking ID `default` may recover the operation, but it does not prove the marketer's own tracking ID was corrected. Defer clearing tracking errors until all parallel API calls for the logical product/offer request finish; clear only if at least one original-ID call succeeded and no call reported a tracking error. Preserve unrelated API errors.

**Why:** The user clarified that fallback success must not hide a still-invalid tracking ID; success on the original ID is the signal that the marketer fixed it. Parallel operations within one product action can disagree, so an immediate success callback must not erase an error reported by another operation in the same action.

**How to apply:** Share a request-scoped error collector across concurrent details, shipping, and link calls; record both tracking failures and original-ID successes, then finalize after the request's API operations complete. Deduplicate equivalent messages against the marketer's persisted error lines atomically. Parse method-level results, recognize `Call succeeds`, retry each failed API operation with `default`, and never count fallback success toward clearing tracking errors.
