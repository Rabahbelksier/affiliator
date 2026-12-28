-- The ordering position is managed by the offers system.
-- Add it only when the existing offers table does not already have it.
ALTER TABLE "offers_modinateur"
    ADD COLUMN IF NOT EXISTS "position" INTEGER;
