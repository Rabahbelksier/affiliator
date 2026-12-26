ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "version" TEXT,
    ADD COLUMN IF NOT EXISTS "text_version_ar" TEXT,
    ADD COLUMN IF NOT EXISTS "text_version_en" TEXT;

DO $$
DECLARE
    should_copy_legacy_settings BOOLEAN;
BEGIN
    SELECT NOT (
        EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'admin'
              AND column_name = 'version'
        )
        AND EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'admin'
              AND column_name = 'text_version_ar'
        )
        AND EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'admin'
              AND column_name = 'text_version_en'
        )
    )
    INTO should_copy_legacy_settings;

    ALTER TABLE "admin"
        ADD COLUMN IF NOT EXISTS "version" TEXT,
        ADD COLUMN IF NOT EXISTS "text_version_ar" TEXT,
        ADD COLUMN IF NOT EXISTS "text_version_en" TEXT;

    IF should_copy_legacy_settings THEN
        INSERT INTO "admin" ("id", "version", "text_version_ar", "text_version_en")
        SELECT
            1,
            "version",
            "text_version_ar",
            "text_version_en"
        FROM "modirateur"
        WHERE "modirateur_id" = '00000'
        ON CONFLICT ("id") DO UPDATE
        SET
            "version" = COALESCE(NULLIF("admin"."version", ''), EXCLUDED."version"),
            "text_version_ar" = COALESCE(
                NULLIF("admin"."text_version_ar", ''),
                EXCLUDED."text_version_ar"
            ),
            "text_version_en" = COALESCE(
                NULLIF("admin"."text_version_en", ''),
                EXCLUDED."text_version_en"
            );
    END IF;
END
$$;
