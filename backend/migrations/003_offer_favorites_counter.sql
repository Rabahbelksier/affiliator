-- 003_offer_favorites_counter.sql
-- Keep complete favorite snapshots on-device. This table stores only whether an
-- app installation currently favors an offer so the shared counter is idempotent.

ALTER TABLE "offers_modinateur"
    ADD COLUMN IF NOT EXISTS "favorit" INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS "app_offer_favorites" (
    "modirateur_id" TEXT NOT NULL,
    "android_id" TEXT NOT NULL,
    "offer_id" BIGINT NOT NULL
        REFERENCES "offers_modinateur" ("id") ON DELETE CASCADE,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY ("modirateur_id", "android_id", "offer_id")
);

CREATE INDEX IF NOT EXISTS "idx_app_offer_favorites_install"
    ON "app_offer_favorites" ("android_id");
