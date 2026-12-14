---
name: OpenAPI prefetch request pattern
description: Generator-safe API shape for background offer preloading.
---

Use a POST preload route with the offer ID in the path and client identity/options in a request body. Keep the ordinary GET route for user-opened details and request counting.

**Why:** Orval's React client and Zod output collided when one operation combined path and query parameters with the same generated `Params` type name. The POST-body shape generated cleanly and separates non-counting preload from counted opens.

**How to apply:** When adding another background data fetch that must not affect usage counters, create a distinct request operation and document it in `lib/api-spec/openapi.yaml`; preserve existing GET behavior for user actions.
