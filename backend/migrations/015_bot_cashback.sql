-- Cashback enrollment, order association, and marketer payout records.
-- Preserve existing shared tables and exact agreed column spellings.

ALTER TABLE "users_bot"
    ADD COLUMN IF NOT EXISTS "cachback" TEXT NOT NULL DEFAULT 'off';

ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "chashback_bot" TEXT NOT NULL DEFAULT 'off',
    ADD COLUMN IF NOT EXISTS "payment_methods" TEXT;

UPDATE "users_bot"
SET "cachback" = 'off'
WHERE "cachback" IS NULL OR BTRIM("cachback") = '';

UPDATE "modirateur"
SET "chashback_bot" = 'off'
WHERE "chashback_bot" IS NULL OR BTRIM("chashback_bot") = '';

CREATE TABLE IF NOT EXISTS "cashback" (
    "modirateur_id" TEXT NOT NULL,
    "order_id" TEXT NOT NULL,
    "traking_id" TEXT,
    "status" TEXT,
    "commission" TEXT,
    "redemption_fee" TEXT,
    "user_id" TEXT
);

ALTER TABLE "cashback"
    ADD COLUMN IF NOT EXISTS "modirateur_id" TEXT,
    ADD COLUMN IF NOT EXISTS "order_id" TEXT,
    ADD COLUMN IF NOT EXISTS "traking_id" TEXT,
    ADD COLUMN IF NOT EXISTS "status" TEXT,
    ADD COLUMN IF NOT EXISTS "commission" TEXT,
    ADD COLUMN IF NOT EXISTS "redemption_fee" TEXT,
    ADD COLUMN IF NOT EXISTS "user_id" TEXT;

CREATE INDEX IF NOT EXISTS "idx_cashback_marketer_order"
    ON "cashback" ("modirateur_id", "order_id");
CREATE INDEX IF NOT EXISTS "idx_cashback_marketer_user_status"
    ON "cashback" ("modirateur_id", "user_id", "status");

CREATE TABLE IF NOT EXISTS "payment_users" (
    "modirateur" TEXT NOT NULL,
    "user_id" TEXT NOT NULL,
    "order_ids" TEXT,
    "payment_method" TEXT,
    "account_number" TEXT,
    "total_withdrawals" NUMERIC(14, 2),
    "status" TEXT,
    "date_request" TIMESTAMPTZ,
    "date_payment" TIMESTAMPTZ
);

ALTER TABLE "payment_users"
    ADD COLUMN IF NOT EXISTS "modirateur" TEXT,
    ADD COLUMN IF NOT EXISTS "user_id" TEXT,
    ADD COLUMN IF NOT EXISTS "order_ids" TEXT,
    ADD COLUMN IF NOT EXISTS "payment_method" TEXT,
    ADD COLUMN IF NOT EXISTS "account_number" TEXT,
    ADD COLUMN IF NOT EXISTS "total_withdrawals" NUMERIC(14, 2),
    ADD COLUMN IF NOT EXISTS "status" TEXT,
    ADD COLUMN IF NOT EXISTS "date_request" TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS "date_payment" TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS "idx_payment_users_marketer_user_status"
    ON "payment_users" ("modirateur", "user_id", "status");

CREATE TABLE IF NOT EXISTS "admin" (
    "id" INTEGER PRIMARY KEY,
    "exchange_rate" NUMERIC(14, 4)
);

ALTER TABLE "admin"
    ADD COLUMN IF NOT EXISTS "id" INTEGER,
    ADD COLUMN IF NOT EXISTS "exchange_rate" NUMERIC(14, 4);
