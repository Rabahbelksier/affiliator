-- Normalize each marketer's Arabic and English bot templates into language rows.
ALTER TABLE "design_bot"
    ADD COLUMN IF NOT EXISTS "language" TEXT,
    ADD COLUMN IF NOT EXISTS "message_start" TEXT,
    ADD COLUMN IF NOT EXISTS "message_offers" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_1" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_2" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_3" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_4" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_5" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_1" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_2" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_3" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_4" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_5" TEXT;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'design_bot'
          AND column_name = 'message_start_ar'
    ) THEN
        UPDATE "design_bot"
        SET
            "language" = COALESCE(NULLIF("language", ''), 'ar'),
            "message_start" = COALESCE("message_start", "message_start_ar"),
            "message_offers" = COALESCE("message_offers", "message_offers_ar"),
            "name_button_1" = COALESCE("name_button_1", "name_button_ar_1"),
            "name_button_2" = COALESCE("name_button_2", "name_button_ar_2"),
            "name_button_3" = COALESCE("name_button_3", "name_button_ar_3"),
            "name_button_4" = COALESCE("name_button_4", "name_button_ar_4"),
            "name_button_5" = COALESCE("name_button_5", "name_button_ar_5"),
            "message_button_1" = COALESCE("message_button_1", "message_button_ar_1"),
            "message_button_2" = COALESCE("message_button_2", "message_button_ar_2"),
            "message_button_3" = COALESCE("message_button_3", "message_button_ar_3"),
            "message_button_4" = COALESCE("message_button_4", "message_button_ar_4"),
            "message_button_5" = COALESCE("message_button_5", "message_button_ar_5");
    END IF;
END $$;

ALTER TABLE "design_bot"
    ALTER COLUMN "modirateur_id" SET NOT NULL,
    ALTER COLUMN "language" SET NOT NULL;

DO $$
DECLARE
    current_pk_name TEXT;
    current_pk_columns TEXT;
BEGIN
    SELECT
        c.conname,
        string_agg(a.attname, ',' ORDER BY key_column.ordinality)
    INTO current_pk_name, current_pk_columns
    FROM pg_constraint AS c
    CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS key_column(attnum, ordinality)
    JOIN pg_attribute AS a
      ON a.attrelid = c.conrelid
     AND a.attnum = key_column.attnum
    WHERE c.conrelid = 'public.design_bot'::regclass
      AND c.contype = 'p'
    GROUP BY c.oid, c.conname;

    IF current_pk_columns IS DISTINCT FROM 'modirateur_id,language' THEN
        IF current_pk_name IS NOT NULL THEN
            EXECUTE format(
                'ALTER TABLE "design_bot" DROP CONSTRAINT %I',
                current_pk_name
            );
        END IF;
        ALTER TABLE "design_bot"
            ADD CONSTRAINT "design_bot_pkey" PRIMARY KEY ("modirateur_id", "language");
    END IF;
END $$;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'design_bot'
          AND column_name = 'message_start_en'
    ) THEN
        INSERT INTO "design_bot" (
            "modirateur_id",
            "language",
            "message_start",
            "message_offers",
            "name_button_1",
            "name_button_2",
            "name_button_3",
            "name_button_4",
            "name_button_5",
            "message_button_1",
            "message_button_2",
            "message_button_3",
            "message_button_4",
            "message_button_5"
        )
        SELECT
            "modirateur_id",
            'en',
            "message_start_en",
            "message_offers_en",
            "name_button_en_1",
            "name_button_en_2",
            "name_button_en_3",
            "name_button_en_4",
            "name_button_en_5",
            "message_button_en_1",
            "message_button_en_2",
            "message_button_en_3",
            "message_button_en_4",
            "message_button_en_5"
        FROM "design_bot"
        WHERE "language" = 'ar'
        ON CONFLICT ("modirateur_id", "language") DO NOTHING;
    END IF;
END $$;

ALTER TABLE "design_bot"
    DROP COLUMN IF EXISTS "message_start_ar",
    DROP COLUMN IF EXISTS "message_offers_ar",
    DROP COLUMN IF EXISTS "name_button_ar_1",
    DROP COLUMN IF EXISTS "name_button_ar_2",
    DROP COLUMN IF EXISTS "name_button_ar_3",
    DROP COLUMN IF EXISTS "name_button_ar_4",
    DROP COLUMN IF EXISTS "name_button_ar_5",
    DROP COLUMN IF EXISTS "message_button_ar_1",
    DROP COLUMN IF EXISTS "message_button_ar_2",
    DROP COLUMN IF EXISTS "message_button_ar_3",
    DROP COLUMN IF EXISTS "message_button_ar_4",
    DROP COLUMN IF EXISTS "message_button_ar_5",
    DROP COLUMN IF EXISTS "message_start_en",
    DROP COLUMN IF EXISTS "message_offers_en",
    DROP COLUMN IF EXISTS "name_button_en_1",
    DROP COLUMN IF EXISTS "name_button_en_2",
    DROP COLUMN IF EXISTS "name_button_en_3",
    DROP COLUMN IF EXISTS "name_button_en_4",
    DROP COLUMN IF EXISTS "name_button_en_5",
    DROP COLUMN IF EXISTS "message_button_en_1",
    DROP COLUMN IF EXISTS "message_button_en_2",
    DROP COLUMN IF EXISTS "message_button_en_3",
    DROP COLUMN IF EXISTS "message_button_en_4",
    DROP COLUMN IF EXISTS "message_button_en_5";
