---
name: AliExpress tracking errors
description: When tracking ID errors are logged and cleared for marketer API calls.
---

Keep AliExpress API errors in the marketer's error log as separate lines. AliExpress can return business errors inside a method-specific `*_response.resp_result` even when HTTP status is 200; inspect `resp_code` and `resp_msg` as well as the top-level `error_response`. A successful affiliate-link response may use `resp_msg: "Call succeeds"` with `resp_code: 200`; treat it as success, not as an error. A request that retries with tracking ID `default` may recover the operation, but it does not prove the marketer's own tracking ID was corrected. Clear tracking-ID error lines only after an API request succeeds using that marketer's original app or bot tracking ID, and preserve unrelated API errors.

**Why:** The user clarified that fallback success must not hide a still-invalid tracking ID; success on the original ID is the signal that the marketer fixed it. Live AliExpress responses showed tracking failures nested in `resp_result` with HTTP 200, and valid affiliate responses using `Call succeeds`; treating that message as an error discards working links and triggers avoidable secondary requests.

**How to apply:** Parse the response envelope and method-level result, recognize AliExpress success code/message pairs, persist actual errors, use the original tracking ID for normal calls, retry only the failed request with `default`, and clear tracking errors only on original-ID success.
