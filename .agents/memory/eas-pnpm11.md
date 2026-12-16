---
name: EAS Build uses pnpm 11
description: Why workspace install config must satisfy pnpm 11 for EAS APK builds while Replit runs pnpm 10.
---
EAS Build images for SDK 58 run pnpm 11 with `--frozen-lockfile`; Replit runs pnpm 10. pnpm 11 ignores `onlyBuiltDependencies` and needs `allowBuilds`, so keep both lists identical in pnpm-workspace.yaml. EAS also rejected lockfile importers that used `catalog:` for zod, so workspace packages pin zod as `^4.6.6` directly.
**Why:** EAS builds failed repeatedly with ERR_PNPM_OUTDATED_LOCKFILE, then ERR_PNPM_IGNORED_BUILDS (esbuild), before these fixes.
**How to apply:** when adding a dependency with build scripts or touching catalogs, verify with `npx pnpm@11 install --frozen-lockfile` in a clean copy.
