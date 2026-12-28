-- 001_initial_schema.sql
-- Versioned, idempotent initial schema matching the agreed Ali Affiliate /
-- Multi-Tenant AliExpress Affiliate Platform specification.
-- Preserves all exact column names, spellings, and capitalization verbatim.
-- Never drops, replaces, truncates, or renames existing tables or columns.

CREATE TABLE IF NOT EXISTS "modirateur" (
    "modirateur_id" TEXT PRIMARY KEY,
    "telegram_teken" TEXT,
    "app_key" TEXT,
    "app_secret" TEXT,
    "bot_traking_id" TEXT,
    "app_traking_id" TEXT,
    "user_name" TEXT,
    "email" TEXT,
    "password" TEXT,
    "subscription_bot" TIMESTAMPTZ,
    "subscription_app" TIMESTAMPTZ,
    "link_app" TEXT,
    "design_text_offer_ar" TEXT,
    "design_text_offer_en" TEXT,
    "messages_error" TEXT
);

CREATE TABLE IF NOT EXISTS "users_bot" (
    "modirateur_id" TEXT NOT NULL,
    "user_id" TEXT NOT NULL,
    "user_name" TEXT,
    "language" TEXT,
    "country" TEXT,
    "request_today" INTEGER NOT NULL DEFAULT 0,
    "request_lastday" INTEGER NOT NULL DEFAULT 0,
    "request_thismonth" INTEGER NOT NULL DEFAULT 0,
    "requests_lastmonth" INTEGER NOT NULL DEFAULT 0,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY ("modirateur_id", "user_id")
);

CREATE TABLE IF NOT EXISTS "users_app" (
    "modirateur_id" TEXT NOT NULL,
    "user_name" TEXT,
    "android_id" TEXT PRIMARY KEY,
    "language" TEXT,
    "country" TEXT,
    "request_today" INTEGER NOT NULL DEFAULT 0,
    "request_lastday" INTEGER NOT NULL DEFAULT 0,
    "request_thismonth" INTEGER NOT NULL DEFAULT 0,
    "requests_lastmonth" INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS "design_bot" (
    "modirateur_id" TEXT PRIMARY KEY,
    "message_start_ar" TEXT,
    "message_offers_ar" TEXT,
    "name_button_ar_1" TEXT,
    "name_button_ar_2" TEXT,
    "name_button_ar_3" TEXT,
    "name_button_ar_4" TEXT,
    "name_button_ar_5" TEXT,
    "message_button_ar_1" TEXT,
    "message_button_ar_2" TEXT,
    "message_button_ar_3" TEXT,
    "message_button_ar_4" TEXT,
    "message_button_ar_5" TEXT,
    "message_start_en" TEXT,
    "message_offers_en" TEXT,
    "name_button_en_1" TEXT,
    "name_button_en_2" TEXT,
    "name_button_en_3" TEXT,
    "name_button_en_4" TEXT,
    "name_button_en_5" TEXT,
    "message_button_en_1" TEXT,
    "message_button_en_2" TEXT,
    "message_button_en_3" TEXT,
    "message_button_en_4" TEXT,
    "message_button_en_5" TEXT
);

CREATE TABLE IF NOT EXISTS "design_app" (
    "modirateur_id" TEXT PRIMARY KEY,
    "sharing_ar" TEXT,
    "sharing_en" TEXT,
    "telegram_link" TEXT,
    "facebook_link" TEXT,
    "instagram_link" TEXT,
    "bot_link" TEXT
);

CREATE TABLE IF NOT EXISTS "coupons" (
    "code_value" TEXT NOT NULL,
    "code_1" TEXT,
    "code_2" TEXT,
    "code_3" TEXT
);

CREATE TABLE IF NOT EXISTS "offers_modinateur" (
    "id" BIGSERIAL PRIMARY KEY,
    "modirateur_id" TEXT NOT NULL,
    "country" TEXT,
    "title" TEXT,
    "current_price" TEXT,
    "final_price" TEXT,
    "Seller_coupon" TEXT,
    "observation" TEXT,
    "link_offer" TEXT,
    "position" INTEGER
);

CREATE INDEX IF NOT EXISTS "idx_offers_modinateur_modirateur_id"
    ON "offers_modinateur" ("modirateur_id");

CREATE INDEX IF NOT EXISTS "idx_users_app_modirateur_id"
    ON "users_app" ("modirateur_id");
