-- Add country targeting to coupons without changing or deleting existing rows.
-- Existing rows remain blank and are excluded until assigned country codes.
ALTER TABLE "coupons"
    ADD COLUMN IF NOT EXISTS "country" TEXT NOT NULL DEFAULT '';
