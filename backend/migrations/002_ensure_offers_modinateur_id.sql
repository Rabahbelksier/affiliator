-- 002_ensure_offers_modinateur_id.sql
-- Safely ensures the agreed unique "id" column exists on "offers_modinateur"
-- without dropping, recreating, or modifying existing records or columns.

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_name = 'offers_modinateur'
    ) AND NOT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'offers_modinateur'
          AND column_name = 'id'
    ) THEN
        ALTER TABLE "offers_modinateur" ADD COLUMN "id" BIGSERIAL;
        ALTER TABLE "offers_modinateur" ADD CONSTRAINT "offers_modinateur_id_unique" UNIQUE ("id");
    END IF;
END $$;
