-- Assign existing coupons to the default marketer and scope new bot requests by owner.
ALTER TABLE "coupons"
    ADD COLUMN IF NOT EXISTS "modirateur_id" TEXT;

UPDATE "coupons"
SET "modirateur_id" = '00000'
WHERE "modirateur_id" IS NULL OR BTRIM("modirateur_id") = '';

ALTER TABLE "coupons"
    ALTER COLUMN "modirateur_id" SET NOT NULL;

CREATE INDEX IF NOT EXISTS "idx_coupons_marketer_country"
    ON "coupons" ("modirateur_id", "country");
