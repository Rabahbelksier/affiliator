-- Add an optional URL alias while preserving the internal marketer ID.
ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "utilisateur" TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS "idx_modirateur_utilisateur_unique"
    ON "modirateur" (LOWER(BTRIM("utilisateur")))
    WHERE NULLIF(BTRIM("utilisateur"), '') IS NOT NULL;
