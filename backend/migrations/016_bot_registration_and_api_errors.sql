-- Registration timestamps and marketer-level API error history.
ALTER TABLE "users_bot"
    ADD COLUMN IF NOT EXISTS "created_at" TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "messages_error" TEXT;
