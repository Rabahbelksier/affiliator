-- Keep one app-user row per marketer and Android installation.
-- Preserve existing records while replacing a global android_id key.
DO $$
DECLARE
    constraint_row RECORD;
    index_row RECORD;
BEGIN
    FOR constraint_row IN
        SELECT
            c.conname,
            array_agg(a.attname::text ORDER BY key_column.ordinality) AS column_names
        FROM pg_constraint c
        JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS key_column(attnum, ordinality)
            ON TRUE
        JOIN pg_attribute a
            ON a.attrelid = c.conrelid
           AND a.attnum = key_column.attnum
        WHERE c.conrelid = 'public.users_app'::regclass
          AND c.contype IN ('p', 'u')
        GROUP BY c.conname
    LOOP
        IF constraint_row.column_names = ARRAY['android_id']::text[] THEN
            EXECUTE format(
                'ALTER TABLE public.users_app DROP CONSTRAINT %I',
                constraint_row.conname
            );
        END IF;
    END LOOP;

    FOR index_row IN
        SELECT i.indexrelid::regclass AS index_name
        FROM pg_index i
        WHERE i.indrelid = 'public.users_app'::regclass
          AND i.indisunique
          AND NOT i.indisprimary
          AND i.indnkeyatts = 1
          AND NOT EXISTS (
              SELECT 1
              FROM pg_constraint c
              WHERE c.conindid = i.indexrelid
          )
          AND (
              SELECT a.attname::text
              FROM unnest(i.indkey) WITH ORDINALITY AS index_column(attnum, ordinality)
              JOIN pg_attribute a
                ON a.attrelid = i.indrelid
               AND a.attnum = index_column.attnum
              WHERE index_column.ordinality = 1
          ) = 'android_id'
    LOOP
        EXECUTE format('DROP INDEX %s', index_row.index_name);
    END LOOP;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_index i
        WHERE i.indrelid = 'public.users_app'::regclass
          AND i.indisunique
          AND i.indnkeyatts = 2
          AND (
              SELECT array_agg(a.attname::text ORDER BY index_column.ordinality)
              FROM unnest(i.indkey) WITH ORDINALITY AS index_column(attnum, ordinality)
              JOIN pg_attribute a
                ON a.attrelid = i.indrelid
               AND a.attnum = index_column.attnum
              WHERE index_column.ordinality <= i.indnkeyatts
          ) = ARRAY['modirateur_id', 'android_id']::text[]
    ) THEN
        CREATE UNIQUE INDEX "idx_users_app_marketer_android_id_unique"
            ON public.users_app ("modirateur_id", "android_id");
    END IF;
END $$;
